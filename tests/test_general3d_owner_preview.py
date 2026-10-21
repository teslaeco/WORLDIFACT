import copy
import io
import json
from pathlib import Path
import struct
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.general3d.publish_owner_preview import build_preview, publish_create_only, DESTINATION, sha

class Store:
    def __init__(self, lost=False): self.objects={}; self.puts=[]; self.lost=lost
    def put_object(self, **args):
        self.puts.append(args)
        assert args['IfNoneMatch']=='*'
        if args['Key'] in self.objects: raise RuntimeError('conflict')
        self.objects[args['Key']]=args
        if self.lost: raise RuntimeError('lost acknowledgement')
    def get_object(self, **args):
        item=self.objects[args['Key']]
        return {'Body':io.BytesIO(item['Body']),'ContentLength':len(item['Body']), 'Metadata':item['Metadata'],'ContentType':item['ContentType']}

class Publication(unittest.TestCase):
    def test_lost_ack_and_repeated_publish_reconcile_identical_bytes(self):
        store=Store(lost=True)
        for _ in range(2):
            result=publish_create_only(store,'model.glb',b'existing derivative','model/gltf-binary')
            self.assertEqual(result['sha256'],sha(b'existing derivative'))
        self.assertEqual(len(store.objects),1)
        self.assertEqual(set(store.objects),{DESTINATION+'model.glb'})
    def test_conflict_is_not_overwritten_and_other_paths_are_refused(self):
        store=Store(); publish_create_only(store,'model.glb',b'original','model/gltf-binary')
        with self.assertRaises(ValueError): publish_create_only(store,'model.glb',b'changed!','model/gltf-binary')
        self.assertEqual(store.objects[DESTINATION+'model.glb']['Body'],b'original')
        for name in ('../game.glb','outputs/game.glb','textures.png'):
            with self.assertRaises(ValueError): publish_create_only(store,name,b'x','image/png')
    def test_preview_keeps_geometry_and_embeds_actual_2k_material_maps(self):
        try: from PIL import Image
        except ImportError: self.skipTest('Pillow is installed by the protected publication workflow')
        doc={'asset':{'version':'2.0'},'buffers':[{'byteLength':16,'uri':'geometry.bin'}],
             'bufferViews':[{'buffer':0,'byteOffset':0,'byteLength':16}], 'accessors':[],
             'meshes':[{'primitives':[]}], 'nodes':[{'mesh':0}], 'scenes':[{'nodes':[0]}],
             'images':[{'uri':'base.png'},{'uri':'material.png'}]}
        before=copy.deepcopy(doc); maps=[]
        for color in ((12,70,25),(0,120,255)):
            output=io.BytesIO();Image.new('RGB',(8,8),color).save(output,format='PNG');maps.append(output.getvalue())
        raw=build_preview(doc,b'0123456789abcdef',maps)
        self.assertEqual(doc,before)
        self.assertEqual(struct.unpack_from('<I',raw,8)[0],len(raw))
        size=struct.unpack_from('<I',raw,12)[0]; embedded=json.loads(raw[20:20+size]); binary=raw[28+size:]
        self.assertEqual(binary[:16],b'0123456789abcdef')
        for key in ('meshes','nodes','scenes','accessors'):self.assertEqual(embedded[key],doc[key])
        for image in embedded['images']:
            view=embedded['bufferViews'][image['bufferView']]
            with Image.open(io.BytesIO(binary[view['byteOffset']:view['byteOffset']+view['byteLength']])) as decoded:
                self.assertEqual(decoded.size,(2048,2048))

if __name__=='__main__':unittest.main()
