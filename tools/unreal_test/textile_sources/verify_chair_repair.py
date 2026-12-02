import bpy,json,hashlib,numpy as np
from pathlib import Path
P=Path(__file__).resolve().parent/'upholstered-chair'
def read(path):
 bpy.ops.wm.open_mainfile(filepath=str(path));deps=bpy.context.evaluated_depsgraph_get();out={}
 for o in bpy.context.scene.objects:
  if o.type!='MESH' or o.name=='Studio floor not exported':continue
  e=o.evaluated_get(deps);m=e.to_mesh();v=np.empty(len(m.vertices)*3,np.float32);m.vertices.foreach_get('co',v);idx=np.empty(len(m.loops),np.int32);m.loops.foreach_get('vertex_index',idx);out[o.name]=hashlib.sha256(v.tobytes()+idx.tobytes()).hexdigest();e.to_mesh_clear()
 return out
a=read(P/'upholstered-chair.blend1');b=read(P/'upholstered-chair.blend');changed=[n for n in b if a.get(n)!=b[n]]
assert set(a)==set(b)
assert len(changed)==4 and all('individual topstitches' in n for n in changed),changed
r={'verified_changed_meshes':changed,'unchanged_meshes':len(b)-len(changed),'scope':'Only topstitch vertex positions; cushions, frame and piping unchanged'}
(P/'stitch-repair-validation.json').write_text(json.dumps(r,indent=2));print(json.dumps(r))
