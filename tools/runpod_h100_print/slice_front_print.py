"""CPU-only slicing evidence for the separately preserved MAKE derivative.

Never prints physically, changes model geometry, approves walls, or calls Runpod.
Reads only this exact job after cleanup. A successful slice is not print approval.
"""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from storage import S3Store, digest
from four_view_worker import prefix, require
from tools.runpod_h100_print.execute_front_print import SPEC, RUN, read_json
from tools.runpod_h100_print.collect import download
from tools.runpod_h100_print.prepare_four_view_masks import seal

PROFILE = """# Provisional engineering review profile, not a selected physical printer.
bed_shape = 0x0,220x0,220x220,0x220
max_print_height = 250
nozzle_diameter = 0.4
filament_diameter = 1.75
filament_type = PLA
layer_height = 0.2
first_layer_height = 0.2
extrusion_width = 0.45
perimeters = 4
top_solid_layers = 5
bottom_solid_layers = 5
fill_density = 20%
fill_pattern = gyroid
support_material = 1
support_material_auto = 1
support_material_buildplate_only = 0
support_material_contact_distance = 0.2
brim_width = 6
skirts = 0
gcode_flavor = marlin2
temperature = 210
first_layer_temperature = 210
bed_temperature = 60
first_layer_bed_temperature = 60
perimeter_speed = 40
external_perimeter_speed = 30
infill_speed = 60
support_material_speed = 40
first_layer_speed = 20
travel_speed = 150
use_relative_e_distances = 0
"""


def gcode_metrics(raw):
    text = raw.decode('utf-8', errors='strict')
    layers = len(re.findall(r'^;LAYER_CHANGE$', text, re.M))
    extrusion_moves = len(re.findall(r'^G1 .*\bE[-+0-9.]+', text, re.M))
    estimates = [line[2:] for line in text.splitlines() if line.startswith('; estimated printing time')]
    filament = [line[2:] for line in text.splitlines() if line.startswith('; filament used')]
    return {'layerChanges':layers, 'extrusionMoves':extrusion_moves,
            'estimatedPrintingTime':estimates, 'filamentEstimates':filament,
            'nonemptyToolpath':layers > 10 and extrusion_moves > 100}


def main():
    spec, cfg = json.loads(SPEC.read_bytes()), json.loads(RUN.read_bytes())
    require(spec['jobId'] == 'd64ab0c5-d386-4ac4-8171-18d5b4d13d48', 'UNEXPECTED_SLICER_JOB')
    store, p = S3Store.from_env(), prefix(spec)
    out = ROOT / 'front-print-slicer-delivery'; out.mkdir(exist_ok=True)
    # This CPU observer may start while the already-submitted GPU job finishes.
    end = time.monotonic() + 2700
    while time.monotonic() < end:
        cleanup = read_json(store, p + 'independent-cleanup.json')
        if cleanup is not None:
            break
        time.sleep(30)
    require(type(cleanup) is dict and cleanup.get('deleted') is True, 'INDEPENDENT_CLEANUP_REQUIRED')
    report = {'jobId':spec['jobId'], 'state':'REFUSED_NO_MAKE', 'sliceCompleted':False,
              'printReady':False, 'physicalPrintVerified':False, 'supplierAccepted':False,
              'sourceGeometryModified':False, 'wallThicknessCertified':False,
              'profile':'PROVISIONAL_GENERIC_FDM_PLA_220X220_0.4_NOZZLE',
              'limitation':'Slicing is a computational check. Wall/joint measurements and physical printer approval remain separate.'}
    with tempfile.TemporaryDirectory(prefix='worldifact-slicer-') as tmp:
        root = Path(tmp)
        checkpoint = read_json(store, p + 'checkpoints/outputs/make.stl.json')
        if checkpoint:
            require(checkpoint.get('jobId') == spec['jobId'], 'MAKE_JOB_CHANGED')
            item = checkpoint['artifact']
            require(item.get('key') == p+'outputs/make.stl' and 0 < item.get('bytes',0) <= 256*1024**2,
                    'MAKE_SCOPE_CHANGED')
            model = root/'make.stl'; download(store.client,store.bucket,item,model)
            require(digest(model) == item['sha256'], 'MAKE_HASH_CHANGED')
            profile = root/'requested.ini'; profile.write_text(PROFILE)
            resolved = root/'resolved.ini'
            tool = ['xvfb-run','-a','prusa-slicer']
            version = subprocess.run(tool+['--version'],capture_output=True,text=True,timeout=60)
            report['slicerVersion'] = (version.stdout+version.stderr).strip()[:1000]
            config = subprocess.run(tool+['--load',str(profile),'--save',str(resolved)],
                                    capture_output=True,text=True,timeout=60)
            require(config.returncode == 0 and resolved.is_file(), 'SLICER_PROFILE_REJECTED')
            gcode = root/'make-review.gcode'
            result = subprocess.run(tool+['--load',str(resolved),'--export-gcode','--center','110,110',
                                         '--output',str(gcode),str(model)],
                                    capture_output=True,text=True,timeout=900)
            log = root/'slicer.log'; log.write_text(result.stdout+'\n'+result.stderr)
            report.update(state='SLICER_FAILED', returnCode=result.returncode, sourceStl=item,
                          requestedProfileSha256=digest(profile),resolvedProfileSha256=digest(resolved))
            if result.returncode == 0 and gcode.is_file():
                metrics = gcode_metrics(gcode.read_bytes()); report['toolpath'] = metrics
                report['sliceCompleted'] = metrics['nonemptyToolpath']
                report['state'] = 'SLICE_COMPLETED_REVIEW_REQUIRED' if metrics['nonemptyToolpath'] else 'EMPTY_TOOLPATH'
            # Keep original MAKE untouched. Save review config, log and actual G-code separately.
            report['files'] = []
            for path in (profile,resolved,log,gcode):
                if path.is_file():
                    item = store.put_file(p+'manufacturing/'+path.name,path,'application/octet-stream')
                    report['files'].append(item)
                    seal(path.read_bytes(),cfg['recipientPublicKeyPem'],out/(path.name+'.sealed'))
        report_file = root/'slicer-qa.json';report_file.write_text(json.dumps(report,indent=2)+'\n')
        require(store.create_json(p+'manufacturing/slicer-qa.json',report),'SLICER_RECEIPT_ALREADY_EXISTS')
        seal(report_file.read_bytes(),cfg['recipientPublicKeyPem'],out/'slicer-qa.json.sealed')
        print(json.dumps({k:report[k] for k in ('jobId','state','sliceCompleted','printReady')}))


if __name__ == '__main__':
    main()
