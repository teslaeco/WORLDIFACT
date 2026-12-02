"""One actual macro render per product, preserving all master geometry."""
import bpy,json,hashlib,sys
from pathlib import Path
from mathutils import Vector
OUT=Path(__file__).resolve().parent
shots={'linen-curtain':{'target':[-.345,-.10,2.4684],'direction':[.1,-1,.1],'scale':.34,'feature':'Open eyelet, header backing and separate geometric stitches'},'tartan-rug':{'target':[0,-1.42,.03],'direction':[.1,-.8,1],'scale':.32,'feature':'Over-under twill geometry and individual twisted fringe strands'},'upholstered-chair':{'target':[.22,-.37,.53],'direction':[.6,-1,.3],'scale':.32,'feature':'Seat panel surface, separate piping and individual sewn stitches'}}
for name,shot in shots.items():
    if '--asset' in sys.argv and name!=sys.argv[sys.argv.index('--asset')+1]:continue
    folder=OUT/name;m=json.loads((folder/'asset-manifest.json').read_text());bpy.ops.wm.open_mainfile(filepath=str(folder/m['blend']));s=bpy.context.scene;s.render.threads_mode='FIXED';s.render.threads=4;s.cycles.samples=96;s.cycles.use_denoising=False;s.render.resolution_x=900;s.render.resolution_y=900;s.render.resolution_percentage=100
    target=Vector(shot['target']);cam=s.camera;cam.data.type='ORTHO';cam.data.ortho_scale=shot['scale'];cam.location=target+Vector(shot['direction']).normalized()*1.6;cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler();s.render.filepath=str(folder/'detail.png');bpy.ops.render.render(write_still=True)
    receipt=dict(shot,image='detail.png',source_sha256=m['glb_sha256'],image_sha256=hashlib.sha256((folder/'detail.png').read_bytes()).hexdigest(),samples=96,resolution=[900,900],engine='Blender Cycles CPU')
    (folder/'detail-receipt.json').write_text(json.dumps(receipt,indent=2));print('DETAIL_COMPLETE',name,flush=True)
