"""Warm the live editor world, then render the accepted GLB using its active RHI."""
import json, math, time, traceback
from pathlib import Path
import unreal

p=Path(__file__).resolve().parent
levels=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors=unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
assert levels.load_level("/Game/WORLDIFACT/Checks/Microphone")
objects=[a for a in actors.get_all_level_actors() if any((c.static_mesh and c.static_mesh.get_path_name().startswith("/Game/WORLDIFACT/Exports/")) for c in a.get_components_by_class(unreal.StaticMeshComponent))]
assert len(objects)>0
bounds=[a.get_actor_bounds(False) for a in objects]
lo=[min(getattr(c,k)-getattr(e,k) for c,e in bounds) for k in ("x","y","z")]
hi=[max(getattr(c,k)+getattr(e,k) for c,e in bounds) for k in ("x","y","z")]
center=unreal.Vector(*[(a+b)*.5 for a,b in zip(lo,hi)])
radius=math.sqrt(sum((b-a)**2 for a,b in zip(lo,hi)))*.5
dist=radius*3.35
pos=unreal.Vector(center.x+.72*dist,center.y-.65*dist,center.z+.24*dist)
aim=unreal.MathLibrary.find_look_at_rotation(pos,center)
def spawn(cls,loc,rot=None):
    return actors.spawn_actor_from_class(cls,loc,rot or unreal.Rotator())
def v(*args):return unreal.Vector(*args)
# Stable ambient reflections are important for metallic materials.
sky=spawn(unreal.SkyLight,center)
s=sky.get_component_by_class(unreal.SkyLightComponent)
s.set_mobility(unreal.ComponentMobility.MOVABLE)
s.set_editor_property("source_type",unreal.SkyLightSourceType.SLS_SPECIFIED_CUBEMAP)
s.set_cubemap(unreal.load_asset("/Engine/MapTemplates/Sky/DaylightAmbientCubemap"))
s.set_intensity(1.5)
s.recapture_sky()
lights=[]
for pitch,yaw,lux in [(-38,138,12),(-20,-58,6),(-55,22,9)]:
    light=spawn(unreal.DirectionalLight,center,unreal.Rotator(roll=0,pitch=pitch,yaw=yaw))
    component=light.get_component_by_class(unreal.DirectionalLightComponent)
    component.set_mobility(unreal.ComponentMobility.MOVABLE)
    component.set_intensity(lux)
    lights.append(light)
ground=spawn(unreal.StaticMeshActor,v(center.x,center.y,lo[2]-.15))
ground.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
ground.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Plane"))
ground.set_actor_scale3d(v(max(1,radius*.40),max(1,radius*.40),1))
camera=spawn(unreal.SceneCapture2D,pos,aim)
capture=camera.get_component_by_class(unreal.SceneCaptureComponent2D)
target=unreal.RenderingLibrary.create_render_target2d(camera,1024,1024,unreal.TextureRenderTargetFormat.RTF_RGBA8,unreal.LinearColor(.33,.35,.36,1))
capture.set_editor_property("texture_target",target)
capture.set_editor_property("capture_source",unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
capture.set_editor_property("fov_angle",43.)
capture.set_editor_property("capture_every_frame",True)
capture.set_editor_property("always_persist_rendering_state",True)
cam_actor=spawn(unreal.CameraActor,pos,aim)
cam_actor.get_component_by_class(unreal.CameraComponent).set_field_of_view(43.)
unreal.UnrealEditorSubsystem.set_level_viewport_camera_info if hasattr(unreal.UnrealEditorSubsystem, "set_level_viewport_camera_info") else None
sub=unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
if hasattr(sub,"set_level_viewport_camera_info"):sub.set_level_viewport_camera_info(pos,aim)
unreal.SystemLibrary.execute_console_command(camera,"r.EyeAdaptationQuality 0")
unreal.SystemLibrary.execute_console_command(camera,"r.MotionBlurQuality 0")
unreal.SystemLibrary.execute_console_command(camera,"r.ScreenPercentage 100")
unreal.EditorPythonScripting.set_keep_python_script_alive(True)
start=time.monotonic()
state={"frames":0,"last":0,"shot":False}
def done():
    unreal.unregister_slate_post_tick_callback(token)
    unreal.EditorPythonScripting.set_keep_python_script_alive(False)
def tick(delta):
    try:
        state["frames"]+=1
        elapsed=time.monotonic()-start
        if elapsed>=7 and state['frames']>=25 and not state['shot']:
            state['shot']=True
            capture.capture_scene()
            unreal.AutomationLibrary.take_high_res_screenshot(1024,1024,str(p/"unreal-microphone-viewport.png"),camera=cam_actor)
        if elapsed>=15 and state['frames']>=45:
            unreal.RenderingLibrary.export_render_target(camera,target,str(p),"unreal-microphone-warm.png")
            unreal.log("WORLDIFACT_WARM_CAPTURE "+json.dumps({"actors":len(objects),"frames":state["frames"],"elapsed":elapsed,"radius":radius}))
            done()
        elif elapsed>120:
            raise RuntimeError("Insufficient editor tick progress.")
    except Exception:
        unreal.log_error(traceback.format_exc());done()
token=unreal.register_slate_post_tick_callback(tick)
unreal.log("WORLDIFACT_WARM_BEGIN "+json.dumps({"radius":radius,"actors":len(objects)}))
