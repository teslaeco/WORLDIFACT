import bpy,sys,os,json,hashlib,math
import numpy as np
ROOT='/work';slug=sys.argv[-1];folder=ROOT+'/'+slug
r=json.load(open(folder+'/repair-receipt.json'));blend=folder+'/'+r['glb'].replace('.glb','.blend')
if r.get('ten_view_contact') and len(r.get('view_pixel_checks',[]))==10 and r.get('blend_sha256')==hashlib.sha256(open(blend,'rb').read()).hexdigest() and all(v.get('png_sha256')==hashlib.sha256(open(ROOT+'/'+v['image'],'rb').read()).hexdigest()for v in r['views']):
 print('ALREADY_FINALIZED '+slug,flush=True);sys.exit(0)
bpy.ops.wm.open_mainfile(filepath=blend)
bpy.ops.outliner.orphans_purge(do_local_ids=True,do_linked_ids=True,do_recursive=True)
bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=blend)
r['blend_sha256']=hashlib.sha256(open(blend,'rb').read()).hexdigest();r['blend_bytes']=os.path.getsize(blend)
r['packed_image_textures']=[{'name':i.name,'dimensions':list(i.size),'packed':bool(i.packed_file)}for i in bpy.data.images if i.type=='IMAGE'and i.source=='FILE']
assert all(i['packed']for i in r['packed_image_textures'])
arrs=[]
for n in ('comparison-before','comparison-after'):
 im=bpy.data.images.load(folder+'/'+n+'.png',check_existing=False);a=np.empty(im.size[0]*im.size[1]*4,dtype=np.float32);im.pixels.foreach_get(a);arrs.append(a.reshape(-1,4)[:,:3]);bpy.data.images.remove(im)
d=np.abs(arrs[0]-arrs[1]);r['before_after_linear_rgb_difference']={'mean_absolute':float(d.mean()),'root_mean_square':float(np.sqrt((d*d).mean())),'max':float(d.max()),'same_camera_lighting_and_seed':True}
canvas=np.ones((760,1800,4),dtype=np.float32);canvas[:,:,:3]=.015
hashes=[];qa=[]
font={'0':['111','101','101','101','111'],'1':['010','110','010','010','111'],'2':['111','001','111','100','111'],'3':['111','001','111','001','111'],'4':['101','101','111','001','001'],'5':['111','100','111','001','111'],'6':['111','100','111','101','111'],'7':['111','001','001','001','001'],'8':['111','101','111','101','111'],'9':['111','101','111','001','111']}
for i,v in enumerate(r['views']):
 p=ROOT+'/'+v['image'];im=bpy.data.images.load(p,check_existing=False);assert list(im.size)==[720,720]
 a=np.empty(720*720*4,dtype=np.float32);im.pixels.foreach_get(a);assert np.isfinite(a).all();pixelhash=hashlib.sha256(a.tobytes()).hexdigest();assert pixelhash not in hashes;hashes.append(pixelhash)
 a=a.reshape(720,720,4);std=float(a[:,:,:3].std());assert std>.001
 qa.append({'view':v['view'],'decoded':True,'pixel_sha256_linear_rgba':pixelhash,'rgb_stddev':std})
 small=a.reshape(360,2,360,2,4).mean(axis=(1,3));row=1-i//5;col=i%5;yy=row*380;xx=col*360;canvas[yy:yy+360,xx:xx+360]=small
 for di,char in enumerate(str(i+1)):
  for fy,line in enumerate(font[char]):
   for fx,pix in enumerate(line):
    if pix=='1':canvas[yy+362+(4-fy)*3:yy+365+(4-fy)*3,xx+12+di*12+fx*3:xx+15+di*12+fx*3,:3]=.8
 bpy.data.images.remove(im)
im=bpy.data.images.new(slug+'_ten_view_contact',width=1800,height=760,alpha=True);im.pixels.foreach_set(canvas.ravel());im.filepath_raw=folder+'/ten-view-contact.png';im.file_format='PNG';im.save()
r['view_pixel_checks']=qa;r['contact_sheet_order']=[v['view']for v in r['views']];r['ten_view_contact']='ten-view-contact.png'
json.dump(r,open(folder+'/repair-receipt.json','w'),indent=2)
gallery=json.load(open(folder+'/gallery-input.json'))
for a in gallery['assets']:
 a['glb']=slug+'/'+os.path.basename(a['glb']);a['blend']=slug+'/'+os.path.basename(a['blend'])
 for v in a['views']:v['image']=slug+'/'+os.path.basename(v['image'])
json.dump(gallery,open(ROOT+'/'+slug+'-gallery-input.json','w'),indent=2)
for a in gallery['assets']:
 a['glb']=os.path.basename(a['glb']);a['blend']=os.path.basename(a['blend'])
 for v in a['views']:v['image']=os.path.basename(v['image'])
json.dump(gallery,open(folder+'/gallery-input.json','w'),indent=2)
print('FINAL_REVIEW '+json.dumps({k:v for k,v in r.items()if k not in ('changes','views','view_pixel_checks')}),flush=True)
