from pathlib import Path
import bpy
root=Path(__file__).resolve().parent
im=bpy.data.images.load(str(root.parent/'coastal-8k/textures/kloppenheim_03_puresky_8k.hdr'))
im.scale(4096,2048)
scene=bpy.context.scene; scene.view_settings.view_transform='AgX';scene.render.image_settings.file_format='JPEG';scene.render.image_settings.quality=89
im.save_render(str(root/'site/coast-game/sky.jpg'),scene=scene)
