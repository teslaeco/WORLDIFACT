from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image,ImageChops,ImageStat
import os,sys,json,io,functools,http.server,threading
root=Path(__file__).resolve().parent
gallery=Path(os.environ.get('WORLDIFACT_GALLERY_ROOT',root.parents[2]/'public'/'test-unreal-worldifact'))
class H(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(H,directory=str(gallery)))
threading.Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.environ.get('CHROME_BIN'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
 page=b.new_page(viewport={'width':420,'height':780},has_touch=True,is_mobile=True,reduced_motion='reduce')
 errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://127.0.0.1:'+str(server.server_port)+'/weaving-hall/lamplight.html')
 live=page.locator('#live');live.wait_for(state='visible',timeout=18000);page.wait_for_timeout(900)
 on=Image.open(io.BytesIO(live.screenshot())).convert('RGB');page.locator('#lamp').tap();page.wait_for_timeout(600)
 off=Image.open(io.BytesIO(live.screenshot())).convert('RGB')
 diff=ImageStat.Stat(ImageChops.difference(on,off)).mean
 assert max(diff)>1,diff
 page.locator('#mode').select_option('studio');assert page.locator('#still').is_visible() and page.locator('#still').get_attribute('src')=='unlit.jpg'
 page.locator('#lamp').tap();page.wait_for_timeout(120);assert page.locator('#still').get_attribute('src')=='lit.jpg'
 assert not errors,errors
 receipt={'browser':'Chromium / SwiftShader WebGL2','mobile_viewport':[420,780],'touch':True,'mobile_live_light_on_off_mean_abs_rgb':diff,'render_comparison_switch':True,'page_errors':errors}
 print(json.dumps(receipt),flush=True);(root/'browser-qa.json').write_text(json.dumps(receipt,indent=2));b.close()
server.shutdown()
