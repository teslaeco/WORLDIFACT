import bpy,json,math
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from bpy_extras.object_utils import world_to_camera_view
R=Path(__file__).resolve().parent;bpy.ops.wm.open_mainfile(filepath=str(R/'studio-monitor-uv-candidate.blend'))
o=bpy.data.objects['Monitor dense wood enclosure'];me=o.data;me.calc_loop_triangles();tree=BVHTree.FromPolygons([v.co for v in me.vertices],[t.vertices for t in me.loop_triangles],all_triangles=True)
plan=json.loads((R/'uv-repair-plan.json').read_text());rr=json.loads((R/'render-comparison-receipt.json').read_text());cam=bpy.context.scene.camera;cam.location=rr['camera_location'];cam.rotation_euler=rr['camera_rotation'];cam.data.type='ORTHO';cam.data.ortho_scale=rr['ortho_scale'];s=bpy.context.scene;s.render.resolution_x=s.render.resolution_y=1024;s.render.resolution_percentage=100;bpy.context.view_layer.update()
direction=o.matrix_world.inverted().to_3x3()@(cam.matrix_world.to_quaternion()@Vector((0,0,-1)));direction.normalize();rows=[]
for row in plan:
 ti=row['triangle'];tri=me.loop_triangles[ti];c=sum([me.vertices[v].co for v in tri.vertices],Vector())/3
 hit,normal,index,distance=tree.ray_cast(c-direction,direction,2);ndc=world_to_camera_view(s,cam,o.matrix_world@c)
 rows.append({'triangle':ti,'closest_hit_triangle':index,'visible':index==ti,'in_frame':0<=ndc.x<=1 and 0<=ndc.y<=1 and ndc.z>0,'ndc':[ndc.x,ndc.y,ndc.z]})
print('VISIBILITY',sum(r['visible'] for r in rows),sum(r['visible'] and r['in_frame'] for r in rows))
mat=me.materials[0];print('UV',[(l.name,l.active_render) for l in me.uv_layers]);print('IMAGE_NODES',[(n.name,n.projection,[(l.from_node.name,l.from_socket.name) for l in n.inputs['Vector'].links]) for n in mat.node_tree.nodes if n.type=='TEX_IMAGE'])
(R/'render-visibility.json').write_text(json.dumps({'visible_affected_triangles':sum(r['visible'] for r in rows),'visible_in_frame_affected_triangles':sum(r['visible'] and r['in_frame'] for r in rows),'rows':rows},indent=2)+'\n')
