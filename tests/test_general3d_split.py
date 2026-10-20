"""No Runpod credentials, private inputs or paid API calls are used in these tests."""
from pathlib import Path
import json,struct,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'/'general3d'))
from split_assets import InvalidAsset,make_glb,read_glb,detach,sha

def synthetic_glb(resolution=8192):
    content=[b'\0'*48,b'\0'*48,b'\0'*48,b'\0'*12,
        b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'+struct.pack('>II',resolution,resolution)+b'fixture']
    binary=b'';views=[]
    for data in content:
        binary+=b'\0'*(-len(binary)%4)
        views.append({'buffer':0,'byteOffset':len(binary),'byteLength':len(data)})
        binary+=data
    doc={'asset':{'version':'2.0'},'buffers':[{'byteLength':len(binary)}],
         'bufferViews':views,
         'accessors':[{'bufferView':i,'count':4 if i!=3 else 6,
                       'componentType':5126 if i!=3 else 5123,
                       'type':('VEC3' if i in (0,2) else 'VEC2' if i==1 else 'SCALAR')}
                      for i in range(4)],
         'images':[{'bufferView':4,'mimeType':'image/png'}],
         'textures':[{'source':0}],
         'materials':[{'name':'wood','pbrMetallicRoughness':{
               'baseColorTexture':{'index':0},'metallicRoughnessTexture':{'index':0}},
               'normalTexture':{'index':0}}],
         'meshes':[{'name':'arbitrary object','primitives':[{'indices':3,'material':0,
                  'attributes':{'POSITION':0,'NORMAL':2,'TEXCOORD_0':1},'mode':4}]}],
         'nodes':[{'mesh':0}],'scenes':[{'nodes':[0]}],'scene':0}
    return make_glb(doc,binary)

class GeneralAssetTests(unittest.TestCase):
    def test_8k_separates_arbitrary_object_without_modifying_source(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'input.glb';source.write_bytes(synthetic_glb())
            hash_before=sha(source.read_bytes())
            manifest=detach(source,root/'new',True)
            self.assertEqual(manifest['geometry']['meshes'],1)
            self.assertEqual(manifest['geometry']['triangles'],2)
            self.assertEqual(manifest['actual8192Maps'],1)
            self.assertFalse(manifest['newNeuralInference'])
            self.assertEqual(sha(source.read_bytes()),hash_before)
            geom,packed=read_glb(root/'new'/'model.geometry.glb')
            self.assertNotIn('images',geom)
            self.assertNotIn('textures',geom)
            self.assertLess(len(packed),1000)
            self.assertEqual(len(geom['bufferViews']),4)
            self.assertNotIn('normalTexture',geom['materials'][0])
            gltf=json.loads((root/'new'/'model.textured.gltf').read_text())
            texture=manifest['images'][0]
            self.assertEqual(gltf['images'][0]['uri'],texture['path'])
            self.assertEqual(sha((root/'new'/texture['path']).read_bytes()),texture['sha256'])
            self.assertEqual(manifest['materials'][0]['maps']['normal'],texture['path'])
            self.assertEqual((root/'new'/'geometry.bin').read_bytes(),packed)

    def test_fake_8k_and_double_paid_ambiguity_refused(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'input.glb';source.write_bytes(synthetic_glb(384))
            with self.assertRaisesRegex(InvalidAsset,'REAL_8192_MAP_REQUIRED'):
                detach(source,root/'result',True)
            self.assertFalse((root/'result').exists())
            detach(source,root/'result')
            with self.assertRaisesRegex(InvalidAsset,'OUTPUT_EXISTS_NEVER_OVERWRITE'):
                detach(source,root/'result')

    def test_corrupted_glb_fails(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'bad.glb';source.write_bytes(b'garbage')
            with self.assertRaises(InvalidAsset):detach(source,root/'result')

    def test_unknown_mesh_extensions_do_not_produce_false_flattening(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'x.glb'
            fake=synthetic_glb();source.write_bytes(fake)
            data,buf=read_glb(source)
            data['extensionsUsed']=['KHR_draco_mesh_compression']
            source.write_bytes(make_glb(data,buf))
            with self.assertRaisesRegex(InvalidAsset,'UNREVIEWED_GLTF_EXTENSION'):
                detach(source,root/'out')

if __name__=='__main__':unittest.main()
