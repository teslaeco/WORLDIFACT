"""Adversarial import-preflight fixtures, never mutations of production assets."""
import copy
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest

import numpy as np
from PIL import Image

import importlib.util
SOURCE = Path(__file__).resolve().parents[2] / "tools/unreal_test/glb_preflight/audit_glb_assets.py"
spec = importlib.util.spec_from_file_location("worldifact_glb_audit", SOURCE)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
GLB, audit_asset, audit_catalog, main, strict_json = (audit.GLB, audit.audit_asset, audit.audit_catalog, audit.main, audit.strict_json)


def fixture(path, mutate=None):
    binary=bytearray();views=[];accessors=[]
    def add(data, component, kind):
        while len(binary)%4:binary.append(0)
        raw=data.tobytes();views.append({'buffer':0,'byteOffset':len(binary),'byteLength':len(raw)})
        binary.extend(raw);accessors.append({'bufferView':len(views)-1,'componentType':component,'count':len(data),'type':kind})
        return len(accessors)-1
    attrs={'POSITION':add(np.array([[0,0,0],[1,0,0],[0,1,0]],'<f4'),5126,'VEC3'),
           'NORMAL':add(np.array([[0,0,1]]*3,'<f4'),5126,'VEC3'),
           'TEXCOORD_0':add(np.array([[0,0],[1,0],[0,1]],'<f4'),5126,'VEC2'),
           'JOINTS_0':add(np.zeros((3,4),'u1'),5121,'VEC4'),
           'WEIGHTS_0':add(np.array([[1,0,0,0]]*3,'<f4'),5126,'VEC4')}
    indices=add(np.array([[0],[1],[2]],'<u2'),5123,'SCALAR')
    matrix=add(np.eye(4,dtype='<f4').reshape(1,16),5126,'MAT4')
    stream=io.BytesIO();Image.new('RGB',(2,2),(100,150,200)).save(stream,format='PNG')
    while len(binary)%4:binary.append(0)
    views.append({'buffer':0,'byteOffset':len(binary),'byteLength':len(stream.getvalue())});binary.extend(stream.getvalue())
    d={'asset':{'version':'2.0'},'buffers':[{'byteLength':len(binary)}],'bufferViews':views,'accessors':accessors,
       'scenes':[{'nodes':[0,1]}],'scene':0,'nodes':[{'mesh':0,'skin':0},{'name':'joint'}],
       'meshes':[{'primitives':[{'attributes':attrs,'indices':indices,'material':0}]}],
       'materials':[{'pbrMetallicRoughness':{'baseColorTexture':{'index':0}}}],
       'textures':[{'source':0}],'images':[{'bufferView':len(views)-1,'mimeType':'image/png'}],
       'skins':[{'joints':[1],'inverseBindMatrices':matrix}]}
    if mutate:mutate(d,binary)
    d['buffers'][0]['byteLength']=len(binary)
    raw=json.dumps(d).encode();raw+=b' '*((-len(raw))%4);binary+=b'\0'*((-len(binary))%4)
    path.write_bytes(struct.pack('<4sII',b'glTF',2,28+len(raw)+len(binary))+struct.pack('<II',len(raw),0x4e4f534a)+raw+struct.pack('<II',len(binary),0x004e4942)+binary)


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.src=self.root/'source';self.src.mkdir();self.path=self.src/'model.glb'
    def tearDown(self):self.tmp.cleanup()
    def audit(self,mutate=None):
        fixture(self.path,mutate);before=self.path.read_bytes()
        report=audit_asset(self.path,{'id':'fixture','glb':'model.glb'})
        self.assertEqual(before,self.path.read_bytes())
        json.dumps(report,allow_nan=False)
        return report
    def codes(self,r):return {i['code']for i in r['issues']}
    def test_valid_embedded_skin(self):
        r=self.audit();self.assertNotEqual(r['status'],'fail')
        self.assertEqual(r['images'][0]['width'],2);self.assertEqual(r['skins'][0]['joints'],1)
    def test_missing_uv_is_error(self):
        def mutate(d,b):del d['meshes'][0]['primitives'][0]['attributes']['TEXCOORD_0']
        self.assertIn('missing_material_uv',self.codes(self.audit(mutate)))
    def test_transform_uv_override_is_respected(self):
        def mutate(d,b):d['materials'][0]['pbrMetallicRoughness']['baseColorTexture']['extensions']={'KHR_texture_transform':{'texCoord':1}}
        self.assertIn('missing_material_uv',self.codes(self.audit(mutate)))
    def test_zero_transform_scale_is_not_silently_passed(self):
        def mutate(d,b):d['materials'][0]['pbrMetallicRoughness']['baseColorTexture']['extensions']={'KHR_texture_transform':{'scale':[0,1]}}
        self.assertIn('singular_texture_transform',self.codes(self.audit(mutate)))
    def test_collapsed_uv_only_quality_warning(self):
        def mutate(d,b):
            off=d['bufferViews'][2]['byteOffset'];b[off:off+24]=bytes(24)
        r=self.audit(mutate);self.assertIn('collapsed_sampled_uv',self.codes(r));self.assertNotEqual(r['status'],'fail')
    def test_out_of_range_joint_even_zero_weight_is_error(self):
        def mutate(d,b):b[d['bufferViews'][3]['byteOffset']+1]=1
        self.assertIn('out_of_range_joint_indices',self.codes(self.audit(mutate)))
    def test_nonfinite_weight_has_serializable_failure(self):
        def mutate(d,b):struct.pack_into('<f',b,d['bufferViews'][4]['byteOffset'],float('nan'))
        r=self.audit(mutate);self.assertEqual(r['status'],'fail');self.assertIn('nonfinite_weights',self.codes(r))
    def test_normalized_byte_weights_are_supported(self):
        def mutate(d,b):
            a=d['accessors'][4];a['componentType']=5121;a['normalized']=True
            off=d['bufferViews'][4]['byteOffset'];b[off:off+12]=bytes([255,0,0,0]*3)
        self.assertNotEqual(self.audit(mutate)['status'],'fail')
    def test_zero_normals_are_errors(self):
        def mutate(d,b):
            off=d['bufferViews'][1]['byteOffset'];b[off:off+36]=bytes(36)
        self.assertIn('invalid_normals',self.codes(self.audit(mutate)))
    def test_external_image_is_not_fetched_or_passed(self):
        def mutate(d,b):d['images'][0]={'uri':'https://example.invalid/private.png'}
        self.assertIn('image_decode',self.codes(self.audit(mutate)))
    def test_index_vectors_rejected(self):
        def mutate(d,b):d['accessors'][5].update(type='VEC3',count=1)
        self.assertEqual(self.audit(mutate)['status'],'fail')
    def test_catalog_path_escape_rejected(self):
        p=self.src/'catalog.json';p.write_text(json.dumps({'assets':[{'id':'escape','glb':'../other.glb'}]}))
        with self.assertRaises(ValueError):audit_catalog(p)
    def test_output_under_source_rejected_without_write(self):
        p=self.src/'catalog.json';p.write_text('{"assets":[]}')
        with self.assertRaises(SystemExit):main(['--catalog',str(p),'--json',str(self.src/'report.json')])
        self.assertFalse((self.src/'report.json').exists())
    def test_existing_report_not_overwritten(self):
        p=self.src/'catalog.json';p.write_text('{"assets":[]}');out=self.root/'report.json';out.write_text('preserve')
        with self.assertRaises(SystemExit):main(['--catalog',str(p),'--json',str(out)])
        self.assertEqual(out.read_text(),'preserve')
    def test_invalid_asset_version(self):
        def mutate(d,b):d['asset']['version']='1.0'
        self.assertEqual(self.audit(mutate)['status'],'fail')
    def test_invalid_primitive_mode(self):
        def mutate(d,b):d['meshes'][0]['primitives'][0]['mode']=99
        self.assertEqual(self.audit(mutate)['status'],'fail')
    def test_boolean_accessor_cannot_hit_integer_cache(self):
        fixture(self.path);g=GLB(self.path);g.array(1)
        with self.assertRaises(ValueError):g.array(True)
    def test_unbacked_huge_accessor_fails_before_allocation(self):
        def mutate(d,b):d['accessors'][0].pop('bufferView');d['accessors'][0]['count']=2**40
        r=self.audit(mutate);self.assertEqual(r['status'],'fail');self.assertIn('memory bound',r['issues'][-1]['message'])
    def test_duplicate_and_nonfinite_json_rejected(self):
        for text in ['{"x":1,"x":2}','{"x":NaN}','{"x":Infinity}']:
            with self.assertRaises(ValueError):strict_json(text)
    def test_zero_quaternion_fails(self):
        def mutate(d,b):d['nodes'][0]['rotation']=[0,0,0,0]
        self.assertIn('nonunit_node_quaternion',self.codes(self.audit(mutate)))
    def test_matrix_and_trs_fails(self):
        def mutate(d,b):d['nodes'][0].update(matrix=np.eye(4).ravel().tolist(),translation=[1,0,0])
        self.assertIn('matrix_and_trs',self.codes(self.audit(mutate)))


if __name__=='__main__':unittest.main()
