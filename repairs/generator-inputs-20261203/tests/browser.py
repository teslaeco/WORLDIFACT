import base64,io,os,hashlib,tempfile,urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image,ImageDraw
from playwright.sync_api import sync_playwright,expect
files=Path(__file__).resolve().parents[1]
cache=tempfile.TemporaryDirectory()
original=Path(cache.name)
STATIC='/world/assets/generator-v21/'
# Keep the fixture coupled to the same two production modules used in the traceback.
for dependency, digest in {'neural-client.js': '56c0d17ba9f6aaee9b4cf36de6b24fa3b21cd7f8e75ea39ac422f51a3c67de75', 'parametric.js': '36089859ab6479b315b598f38a88671041c4d8891c22e264369d84cb2b07e79f'}.items():
 source = os.environ.get('WF_FIXTURE_MODULES')
 data = (Path(source)/dependency).read_bytes() if source else urllib.request.urlopen('https://worldifact.com'+STATIC+dependency,timeout=30).read()
 assert hashlib.sha256(data).hexdigest()==digest,dependency
 (original/dependency).write_bytes(data)
def ref(alpha):
 i=Image.new('RGBA' if alpha else 'RGB',(100,100),(0,0,0,0) if alpha else '#306050'); ImageDraw.Draw(i).rectangle((20,20,80,80),fill='red')
 out=io.BytesIO(); i.save(out,format='PNG');return out.getvalue()
png=ref(True)
stubs={
'native-login.js':"export function attachLogin(){return ()=>{}}",
'native-gpu.js':"export function watchGpuReview(){return ()=>{}}",
'native-terrain.js':"export function terrainPanel(){return {active:false}}",
'creation-stage.js':"export function creationStage(){return {running(){},reset(){}}}",
'media-modes.js':"export function makeMedia(){}; export function clearMedia(){}",
'native-viewer.js':"export async function mountViewer(){return ()=>{}}",
'main-C_bhyzv3.js':"export const N=[]",
'blueprintClient-CphWx4T5.js':"export class a{restore(){} recoverCurrent(){} dismissCurrent(){}}; export const l=()=>true",
}
def run(ctx,guest=False):
 posts=[];images=[]; errs=[];pn=0;pg=ctx.new_page();pg.on('pageerror',lambda e:errs.append(str(e)))
 def mock(r):
  nonlocal pn
  path=urlsplit(r.request.url).path
  def api(data,status=200):return r.fulfill(json=data,status=status)
  if path=='/': return r.fulfill(content_type='text/html',body='<meta name="viewport" content="width=device-width,initial-scale=1"><div id="wf-prompt-dock"><form id="prompt"></form></div><script src="'+STATIC+'native-generator.js" type="module"></script>')
  if path.startswith(STATIC):
   name=path.split('/')[-1]
   src=stubs[name] if name in stubs else ((files/name) if (files/name).is_file() else original/name).read_text()
   return r.fulfill(content_type='text/javascript',body=src)
  if path=='/api/account/session':return api({'user':None if guest else {'id':'fixture'}})
  if path=='/api/images/status':return api({'ready':True,'terms':{'revision':'image-5-v2','points':5},'models':['gpt-image-2.5-flare']})
  if path=='/api/studio/neural/status':return api({'available':True,'engines':['r6']})
  if path=='/api/images' and r.request.method=='POST':
   body=r.request.post_data_json;images.append(body);return api({'job':{'id':body['id'],'state':'completed','settlement':'charged'}})
  if path.startswith('/api/images/') and path.endswith('/file'):return r.fulfill(content_type='image/png',body=png)
  if '/api/studio/neural/jobs/' in path:
   if r.request.method=='POST':posts.append(r.request.post_data_json);return api({})
   return api({'state':'failed','detail':'Fixture completed without queueing a paid job'})
  return api({},404)
 pg.route('**/*',mock);pg.goto('http://localhost/');pg.locator('#promptText').fill('Smok z dziewczyną w lesie')
 submit=pg.locator('#wf-native-generate');expect(submit).to_be_enabled(timeout=10000);expect(submit).to_be_visible()
 assert pg.evaluate("document.querySelector('#wf-native-generate').compareDocumentPosition(document.querySelector('#wf-native-references')) & Node.DOCUMENT_POSITION_FOLLOWING")
 assert not posts and not images
 if guest:
  assert 'zaloguj' in submit.inner_text();print('PASS guest/mobile: prompt enables visible consent/login action; no paid requests');return
 expect(submit).to_contain_text('5 pkt')
 submit.dblclick();pg.wait_for_function("!!document.querySelector('#wf-native-job').textContent")
 assert len(images)==1 and len(posts)==1,(images,len(posts),errs,pg.locator('#wf-native-status').inner_text());assert images[0]['acceptedPoints']==5
 assert posts[0]['photo'].startswith('data:image/png;base64,') and posts[0]['prompt'].startswith('Smok')
 expect(submit).to_be_enabled();submit.click();pg.wait_for_timeout(180);assert len(images)==1 and len(posts)==2
 print('PASS text-only: price before submit, double-click a single image order, retry reuses image, reference sent to R6')
 pg.locator('#wf-native-files').set_input_files({'name':'wycinek.png','mimeType':'image/png','buffer':png})
 expect(pg.locator('#wf-native-quote')).to_contain_text('wycinek.png')
 submit.click();pg.wait_for_timeout(220);assert len(images)==1 and len(posts)==3
 data=Image.open(io.BytesIO(base64.b64decode(posts[-1]['photo'].split(',')[1])));assert data.getpixel((0,0))[3]==0 and data.getpixel((50,50))[3]==255
 print('PASS uploaded PNG: original alpha reaches neural POST; no image billing')
 pg.locator('#wf-native-references button').last.click();expect(pg.locator('#wf-native-references select')).to_have_count(0);expect(pg.locator('#wf-native-add')).to_be_enabled()
 pg.locator('#wf-native-files').set_input_files({'name':'scena.png','mimeType':'image/png','buffer':ref(False)})
 expect(pg.locator('#wf-native-quote')).to_contain_text('scena.png');pg.get_by_role('button',name='Zaznacz obiekt').click();cn=pg.locator('dialog canvas')
 for x,y in [(10,10),(90,10),(50,90)]:cn.click(position={'x':x,'y':y})
 pg.get_by_role('button',name='Zastosuj obrys').click();expect(pg.locator('#wf-native-quote')).to_contain_text('z zaznaczonym obrysem')
 submit.click();pg.wait_for_timeout(210);assert len(images)==1 and len(posts)==4
 data=Image.open(io.BytesIO(base64.b64decode(posts[-1]['photo'].split(',')[1])));assert data.getpixel((0,0))[3]==0 and data.getpixel((50,45))[3]==255
 pg.reload();expect(pg.locator('#wf-native-quote')).to_contain_text('z zaznaczonym obrysem')
 print('PASS masked scene: outside transparent, subject opaque, saved across refresh')
 pg.locator('#wf-native-files').set_input_files({'name':'bok.png','mimeType':'image/png','buffer':png});views=pg.locator('#wf-native-references select')
 expect(views).to_have_count(2);views.nth(0).select_option('front'); pg.wait_for_timeout(70); views.nth(1).select_option('left')
 expect(pg.locator('#wf-native-quote')).to_contain_text('scena.png (przód), bok.png (lewy bok)');expect(submit).to_be_enabled()
 assert not errs,errs
 print('PASS multiview: named oriented references and roles, no image purchase')
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_BINARY'),args=['--no-sandbox','--disable-gpu'])
 for guest in [True,False]:
  with browser.new_context(viewport={'width':375,'height':760}) as ctx:run(ctx,guest)
