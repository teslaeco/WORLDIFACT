"""Correct the derived master's explicit UV selection, preserving source scene."""
import bpy,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
p=ROOT/'coastal-world-8k-material-study.blend'
bpy.ops.wm.open_mainfile(filepath=str(p))
mat=bpy.data.materials['Poly Haven aerial_beach_01 — native 8K scanned sand']
nt=mat.node_tree
uv=nt.nodes.new('ShaderNodeUVMap');uv.uv_map='CoastalMetricUV';uv.label='World-metric XY / 30m'
for n in nt.nodes:
    if n.type=='TEX_IMAGE': nt.links.new(uv.outputs['UV'],n.inputs['Vector'])
for name in ['Sculpted dune sand terrain','Wet intertidal sand']:
    obj=bpy.data.objects[name]
    obj.data.uv_layers.active=obj.data.uv_layers['CoastalMetricUV']
    obj.data.uv_layers['CoastalMetricUV'].active_render=True
bpy.context.scene.cycles.use_denoising=False
bpy.ops.wm.save_as_mainfile(filepath=str(p),compress=True)
report=json.loads((ROOT/'scene-evidence.json').read_text())
report['explicit_uv_map']='CoastalMetricUV'
report['master_sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
report['master_bytes']=p.stat().st_size
report['denoising_enabled']=False
(ROOT/'scene-evidence.json').write_text(json.dumps(report,indent=2))
print('MASTER_UV_FIX_SAVED',report['master_sha256'],flush=True)
