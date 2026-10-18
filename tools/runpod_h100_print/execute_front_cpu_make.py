"""Bounded CPU repair/slice/render of an existing job; never a model/GPU request."""
import json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from storage import S3Store,digest
from tools.runpod_h100_print.execute_front_print import SPEC,RUN,read_json,prefix,require
from tools.runpod_h100_print.collect import download
from tools.runpod_h100_print.repair_front_print import SOURCE_SHA
from tools.runpod_h100_print.slice_front_print import PROFILE,gcode_metrics
from tools.runpod_h100_print.prepare_four_view_masks import seal


def main():
    spec,cfg=json.loads(SPEC.read_bytes()),json.loads(RUN.read_bytes())
    require(spec['jobId']=='d64ab0c5-d386-4ac4-8171-18d5b4d13d48','EXACT_JOB_REQUIRED')
    store=S3Store.from_env();p=prefix(spec);outprefix=p+'manufacturing/cpu-solid-v4/'
    cleanup=read_json(store,p+'independent-cleanup.json');require(cleanup and cleanup.get('deleted') is True,'GPU_CLEANUP_REQUIRED')
    item=read_json(store,p+'checkpoints/outputs/game.glb.json')['artifact']
    require(item['key']==p+'outputs/game.glb' and item['sha256']==SOURCE_SHA,'SOURCE_CHANGED')
    require(store.create_json(outprefix+'claim.json',{'sourceSha256':SOURCE_SHA,'githubRunId':os.environ['GITHUB_RUN_ID'],'cpuOnly':True}),'CPU_REVISION_ALREADY_CLAIMED')
    delivery=ROOT/'front-cpu-make-delivery';delivery.mkdir(exist_ok=True)
    files={};groups=[];final_group=None;failure=None;repair={};slice_report={'sliceCompleted':False}
    with tempfile.TemporaryDirectory(prefix='front-cpu-make-') as tmp:
        root=Path(tmp);source=root/'game.glb';download(store.client,store.bucket,item,source)
        def preserve(path,group):
            key=group+'/'+path.name
            if key in files:
                require(digest(path)==files[key]['sha256'],'CPU_SAVED_FILE_CHANGED');return
            item=store.put_file(outprefix+key,path,'application/octet-stream');files[key]=item
            if path.name!='voxel-solid.npz':seal(path.read_bytes(),cfg['recipientPublicKeyPem'],delivery/(group+'__'+path.name+'.sealed'))
        def persist_group(directory,final=False):
            for path in sorted(directory.iterdir()):
                if path.is_file() and (final or path.name!='repair-qa.json'):preserve(path,directory.name)
        def phase(directory,name):
            subprocess.run([sys.executable,str(ROOT/'tools/runpod_h100_print/repair_front_print.py'),str(source),str(directory),'--phase',name],check=True,timeout=1200)
            snapshot=directory/(name+'-qa.json');snapshot.write_bytes((directory/'repair-qa.json').read_bytes())
            persist_group(directory,final=name=='thickness')
        try:
            result=root/'initial';groups.append(result)
            for name in ('grid','surface','thickness'):phase(result,name)
            repair=json.loads((result/'repair-qa.json').read_text())
            for iteration in range(1,3):
                if repair['wallThickness']['samplesBelowThreshold']==0:break
                previous=result;result=root/('refined-'+str(iteration));result.mkdir();groups.append(result)
                shutil.copyfile(previous/'voxel-solid.npz',result/'voxel-solid.npz')
                shutil.copyfile(previous/'repair-qa.json',result/'repair-qa.json')
                patches=json.loads((previous/'reinforcements.json').read_text()) if (previous/'reinforcements.json').exists() else {'radiusMm':2.0,'centersMmBeforeGrounding':[]}
                points=json.loads((previous/'thin-samples.json').read_text())['chordMidpointsMmAfterGrounding']
                for point in points:point[2]-=repair['floorTranslationMm']
                patches['centersMmBeforeGrounding'].extend(points)
                require(len(patches['centersMmBeforeGrounding'])<=10000,'REINFORCEMENT_SCOPE_LIMIT')
                (result/'reinforcements.json').write_text(json.dumps(patches,indent=2)+'\n')
                for name in ('surface','thickness'):phase(result,name)
                repair=json.loads((result/'repair-qa.json').read_text())
            final_group=result.name
            require(repair.get('stage')=='CPU_REPAIR_COMPLETED' and repair['topologyPassed'],'CPU_REPAIR_INCOMPLETE')
            profile=result/'requested.ini';profile.write_text(PROFILE);resolved=result/'resolved.ini'
            tool=['xvfb-run','-a','prusa-slicer']
            version=subprocess.run(tool+['--help'],capture_output=True,text=True,timeout=60)
            config=subprocess.run(tool+['--load',str(profile),'--save',str(resolved)],capture_output=True,text=True,timeout=60)
            (result/'slicer-config.log').write_text(config.stdout+'\n'+config.stderr)
            require(config.returncode==0 and resolved.is_file(),'SLICER_PROFILE_REJECTED')
            gcode=result/'make-ASSESSMENT_ONLY.gcode'
            run=subprocess.run(tool+['--load',str(resolved),'--export-gcode','--center','110,110','--output',str(gcode),str(result/'make.stl')],capture_output=True,text=True,timeout=1200)
            (result/'slicer.log').write_text(run.stdout+'\n'+run.stderr)
            slice_report={'returnCode':run.returncode,'sliceCompleted':False,'printReady':False,
                'physicalPrintVerified':False,'supplierAccepted':False,'slicerMayRepairInternally':True,
                'versionHelpFirstLines':(version.stdout+version.stderr).splitlines()[:5],
                'requestedProfileSha256':digest(profile),'resolvedProfileSha256':digest(resolved),'sourceStlSha256':digest(result/'make.stl')}
            if run.returncode==0 and gcode.is_file():
                metrics=gcode_metrics(gcode.read_bytes());slice_report.update(toolpath=metrics,sliceCompleted=metrics['nonemptyToolpath'])
            (result/'slicer-qa.json').write_text(json.dumps(slice_report,indent=2)+'\n');persist_group(result,final=True)
            with (result/'blender.log').open('w') as log:
                subprocess.run(['blender','--background','--threads','2','--python',str(ROOT/'tools/runpod_h100_print/render_front_make.py'),'--',str(result)],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
            require(digest(source)==SOURCE_SHA,'ORIGINAL_MODEL_CHANGED')
        except Exception as error:
            failure=type(error).__name__
        finally:
            # Preserve partial files as well; a failed render/slice cannot discard meshes.
            for group in groups:
                if group.is_dir():persist_group(group,final=True)
            receipt={'jobId':spec['jobId'],'revision':'cpu-solid-v4','sourceSha256':SOURCE_SHA,'cpuOnly':True,
                'printReady':False,'files':list(files.values()),'finalGroup':final_group,'failure':failure,
                'topologyPassed':repair.get('topologyPassed',False),'wallThickness':repair.get('wallThickness'),
                'sliceCompleted':slice_report.get('sliceCompleted',False)}
            require(store.create_json(outprefix+'result.json',receipt),'CPU_RECEIPT_CONFLICT')
            seal(json.dumps(receipt,indent=2).encode(),cfg['recipientPublicKeyPem'],delivery/'result.json.sealed')
            print(json.dumps({k:v for k,v in receipt.items() if k!='files'}))
        require(failure is None,'CPU_MAKE_REVIEW_FAILED')


if __name__=='__main__':main()
