"""Offline storage/state/format tests; fixture geometry is not an H100 result."""
from pathlib import Path
import base64
import hashlib
import json
import os
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import trimesh

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
sys.path.insert(0,str(ROOT/'tests'))
from contracts import Rejected
from handler import execute
from print_artifacts import write_stl,write_3mf,print_export_set
from test_h100_print_contract import h100_job,enabled_context,FIX
from test_worker import Store,FakeEngine

APPROVALS={'printReady':False,'supplierAccepted':False,'visualAccepted':False}
TEXTURE={'status':'VERIFIED_EXPORTED_TEXTURE_DIMENSIONS','fixtureOnly':True}
MAKE={'make.glb','make.stl','make.3mf','make.blend'}


class H100FixtureEngine(FakeEngine):
    def __init__(self,bad_gpu=False):super().__init__();self.bad_gpu=bad_gpu
    def __call__(self,source,mask,job,out,preserve):
        report=super().__call__(source,mask,job,out,preserve)
        (out/'texture-evidence.json').write_text(json.dumps(TEXTURE))
        preserve(out/'texture-evidence.json')
        report.update(textureEvidence=TEXTURE,gpu={
            'name':'OFFLINE H100 FIXTURE','computeCapability':[9,0],
            'vramBytes':80_000_000_000,'kernelPreflight':{'status':'PASS'},
            'configuredImage':enabled_context(job)['WORLDIFACT_H100_PRINT_IMAGE'],
            'source':'OFFLINE_TEST_DOUBLE_NOT_PROVIDER_EVIDENCE'})
        if self.bad_gpu:report['gpu']['computeCapability']=[8,0]
        return report


def fixture_export(make=False,missing=None,refuse_with_files=False):
    def export(source,out,seconds,*,preserve,profile,print_profile):
        assert profile=='h100_print' and print_profile['heightMm']==200
        out.mkdir()
        def save(name,data):
            (out/name).write_bytes(data);preserve(out/name)
        save('game.glb',source.read_bytes())
        save('source.blend',b'OFFLINE STORAGE FIXTURE; NOT A BLENDER PROJECT')
        for name in ('qa.initial.json','scene-report.json'):
            save(name,json.dumps({**APPROVALS,'fixtureOnly':True}).encode())
        if make:
            mesh=trimesh.creation.box(extents=(40,60,200))
            for name in sorted(MAKE):
                if name==missing:continue
                if name=='make.glb':save(name,source.read_bytes())
                elif name=='make.stl':write_stl(out/name,mesh.vertices,mesh.faces);preserve(out/name)
                elif name=='make.3mf':write_3mf(out/name,mesh.vertices,mesh.faces);preserve(out/name)
                else:save(name,b'OFFLINE MAKE STORAGE FIXTURE; NOT A BLENDER PROJECT')
        qa={**APPROVALS,'status':'REVIEW_REQUIRED' if make and not refuse_with_files else 'REFUSED',
            'makeArtifactsExported':make and not refuse_with_files,'fixtureOnly':True}
        save('print-qa.json',json.dumps(qa).encode())
        for kind in ('pbr','clay'):
            for view in ('front','three_quarter','side','back'):
                save(f'{kind}_{view}.png',base64.b64decode(FIX['referenceBase64']))
        save('qa.json',json.dumps({**APPROVALS,'fixtureOnly':True}).encode())
    return export


def run(store=None,engine=None,export=None,environment=None):
    job=h100_job()
    with patch.dict(os.environ,enabled_context(job) if environment is None else environment,clear=True), \
            patch('engine.inspect_glb_textures',return_value={**TEXTURE,'deliveredFixture':True}):
        return execute({'input':job},store or Store(),engine or H100FixtureEngine(),
            export or fixture_export(),enabled=True,now_ms=FIX['nowMs'])


class H100DurablePipeline(unittest.TestCase):
    def test_opt_in_exact_job_scope_and_image_required_before_claim(self):
        environment=enabled_context(h100_job())
        for field,value in [('ENABLE_H100_PRINT_EXPERIMENT','false'),
                            ('WORLDIFACT_H100_PRINT_JOB_ID','wrong'),
                            ('WORLDIFACT_H100_PRINT_SCOPE','wrong'),
                            ('WORLDIFACT_H100_PRINT_IMAGE','mutable:tag')]:
            with self.subTest(field=field):
                store=Store();before=dict(store.values);engine=H100FixtureEngine()
                with self.assertRaises(Rejected):run(store,engine,environment={**environment,field:value})
                self.assertEqual(store.values,before);self.assertEqual(engine.calls,0)

    def test_explicit_make_refusal_keeps_real_game_bytes_and_qa(self):
        store=Store();result=run(store)
        self.assertEqual(result['state'],'REVIEW_REQUIRED')
        self.assertEqual(result['makeStatus'],'REFUSED');self.assertFalse(result['makeArtifactsExported'])
        self.assertEqual(len(result['artifacts']),18)
        self.assertEqual(result['gpuEvidence']['computeCapability'],[9,0])
        self.assertTrue(result['gameTextureEvidence']['deliveredFixture'])
        for name in ('supplierAccepted','printReady','visualAccepted','physicalPrintVerified','slicerVerified'):
            self.assertIs(result[name],False)
        for artifact in result['artifacts']:
            self.assertEqual(hashlib.sha256(store.values[artifact['key']]).hexdigest(),artifact['sha256'])
            suffix=artifact['key'].split(h100_job()['jobId']+'/',1)[1]
            prefix=artifact['key'][:-len(suffix)]
            self.assertIn(prefix+'checkpoints/'+suffix+'.json',store.values)

    def test_all_four_make_exports_are_required_and_never_certified(self):
        result=run(export=fixture_export(make=True))
        self.assertEqual(result['state'],'REVIEW_REQUIRED');self.assertEqual(len(result['artifacts']),22)
        self.assertTrue(result['makeArtifactsExported']);self.assertFalse(result['printReady'])
        for absent in MAKE:
            with self.subTest(absent=absent):
                result=run(export=fixture_export(make=True,missing=absent))
                self.assertEqual(result['state'],'FAILED_RECONCILE')
                self.assertFalse(result['automaticRetryAllowed'])

    def test_refusal_cannot_smuggle_make_downloads(self):
        result=run(export=fixture_export(make=True,refuse_with_files=True))
        self.assertEqual(result['state'],'FAILED_RECONCILE')

    def test_missing_gpu_evidence_rejects_before_blender_preserving_raw(self):
        def must_not_run(*args,**kwargs):self.fail('Blender started despite failed GPU evidence')
        result=run(engine=H100FixtureEngine(bad_gpu=True),export=must_not_run)
        self.assertEqual(result['state'],'FAILED_RECONCILE');self.assertEqual(result['failedStage'],'RECONSTRUCTION')
        self.assertEqual(len(result['artifacts']),4)

    def test_redelivery_does_not_run_inference_again_after_success_or_partial_failure(self):
        for export in (fixture_export(make=True),fixture_export(make=True,missing='make.stl')):
            store=Store();engine=H100FixtureEngine();first=run(store,engine,export)
            second=run(store,engine,export)
            self.assertEqual(first,second);self.assertEqual(engine.calls,1)

    def test_bad_delivered_texture_stops_before_uploading_game(self):
        job=h100_job();store=Store()
        with patch.dict(os.environ,enabled_context(job),clear=True), \
                patch('engine.inspect_glb_textures',side_effect=Rejected('TEXTURE_DIMENSIONS_OR_FORMAT_MISMATCH')):
            result=execute({'input':job},store,H100FixtureEngine(),fixture_export(),
                enabled=True,now_ms=FIX['nowMs'])
        self.assertEqual(result['state'],'FAILED_RECONCILE')
        self.assertEqual(len(result['artifacts']),4)


class ManufacturingFileFormats(unittest.TestCase):
    def test_actual_stl_and_3mf_have_same_complete_geometry_and_millimeter_bounds(self):
        mesh=trimesh.creation.box(extents=(40,60,200));mesh.apply_translation((13,-17,100))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);stl=root/'candidate.stl';three=root/'candidate.3mf'
            write_stl(stl,mesh.vertices,mesh.faces);write_3mf(three,mesh.vertices,mesh.faces)
            raw=stl.read_bytes();self.assertEqual(len(raw),84+50*len(mesh.faces))
            self.assertEqual(struct.unpack_from('<I',raw,80)[0],len(mesh.faces))
            decoded=trimesh.load_mesh(stl)
            np.testing.assert_allclose(decoded.bounds,mesh.bounds,atol=1e-6)
            self.assertTrue(decoded.is_watertight);self.assertGreater(decoded.volume,0)
            with zipfile.ZipFile(three) as archive:
                self.assertIsNone(archive.testzip())
                document=ET.fromstring(archive.read('3D/3dmodel.model'))
                self.assertEqual(document.attrib['unit'],'millimeter')
                ns={'m':'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'}
                vertices=np.array([[float(e.attrib[k]) for k in ('x','y','z')]
                    for e in document.findall('.//m:vertex',ns)])
                faces=np.array([[int(e.attrib[k]) for k in ('v1','v2','v3')]
                    for e in document.findall('.//m:triangle',ns)])
                np.testing.assert_array_equal(vertices,mesh.vertices)
                np.testing.assert_array_equal(faces,mesh.faces)
                self.assertEqual(len(document.findall('.//m:build/m:item',ns)),1)

    def test_invalid_indices_nonfinite_and_unrepresentable_stl_rejected(self):
        vertices=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for writer in (write_stl,write_3mf):
                for bad_vertices,bad_faces in ((vertices,[[0,1,99]]),
                        (vertices,[[0.,1.,2.]]),(vertices*np.nan,[[0,1,2]])):
                    with self.assertRaises(ValueError):writer(root/'bad',bad_vertices,bad_faces)
            with self.assertRaisesRegex(ValueError,'STL_COORDINATE_RANGE'):
                write_stl(root/'overflow.stl',vertices*1e100,[[0,1,2]])

    def test_report_group_must_match_and_all_approvals_false(self):
        report={**APPROVALS,'status':'REVIEW_REQUIRED','makeArtifactsExported':True}
        self.assertEqual(print_export_set(report,MAKE),MAKE)
        for key in APPROVALS:
            with self.assertRaisesRegex(ValueError,'INVALID_PRINT_REPORT'):
                print_export_set({**report,key:True},MAKE)
        with self.assertRaisesRegex(ValueError,'UNREPORTED_MAKE_EXPORT'):
            print_export_set({**report,'status':'REFUSED','makeArtifactsExported':False},MAKE)


if __name__=='__main__':unittest.main(verbosity=2)
