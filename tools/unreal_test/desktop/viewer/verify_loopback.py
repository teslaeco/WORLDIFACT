import argparse, asyncio, struct, tempfile
from pathlib import Path
from aiohttp import web, WSMsgType
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.options import Options
const_args=argparse.ArgumentParser()
const_args.add_argument('novnc',type=Path)
const_args.add_argument('--geckodriver',default='geckodriver')
const_args.add_argument('--firefox',default='/usr/bin/firefox')
args=const_args.parse_args()
workspace=tempfile.TemporaryDirectory(prefix='worldifact-rfb-test-')
temp=workspace.name
src=Path(temp)/'site'
src.mkdir(exist_ok=True)
original=args.novnc.resolve()
for name in ('core','vendor'):
 if not (src/name).exists():(src/name).symlink_to(original/name)
assets=Path(__file__).resolve().parent/'worldifact-input'
if not (src/'worldifact-input').exists():(src/'worldifact-input').symlink_to(assets)
(src/'app').mkdir(exist_ok=True)
(src/'app/ui.js').write_text("""import RFB from '../core/rfb.js';
const root=document.getElementById('noVNC_container');
const rfb=new RFB(root,'ws://'+location.host+'/rfb'); const UI={rfb,connected:false};
rfb.addEventListener('connect',()=>{UI.connected=true;document.documentElement.classList.add('noVNC_connected')});
export default UI;""")
(src/'index.html').write_text('<style>#noVNC_container{width:640px;height:480px}</style><div id="noVNC_container"></div><link rel="stylesheet" href="worldifact-input/panel.css"><script type="module" src="worldifact-input/panel.js"></script>')
input_packets=[]
async def sock(request):
 w=web.WebSocketResponse();await w.prepare(request)
 async def recv(): return (await w.receive()).data
 await w.send_bytes(b'RFB 003.008\n');assert (await recv())==b'RFB 003.008\n'
 await w.send_bytes(b'\x01\x01');assert (await recv())==b'\x01'
 await w.send_bytes(bytes(4));await recv()
 await w.send_bytes(struct.pack('>HHBBBBHHHBBB3xI',640,480,32,24,0,1,255,255,255,16,8,0,4)+b'test')
 async for msg in w:
  if msg.type!=WSMsgType.BINARY:continue
  buf=msg.data
  while buf:
   kind=buf[0]
   if kind==0:n=20
   elif kind==2:n=4+4*struct.unpack_from('>H',buf,2)[0]
   elif kind==3:n=10
   elif kind==4:
    n=8;input_packets.append(('k',buf[1],struct.unpack_from('>I',buf,4)[0]))
   elif kind==5:
    n=6;input_packets.append(('m',buf[1],*struct.unpack_from('>HH',buf,2)))
   else:break
   buf=buf[n:]
 return w
async def static(request):
 f=src / request.match_info['path']
 if not f.exists() or not f.is_file() or '..' in request.match_info['path'].split('/'):raise web.HTTPNotFound()
 return web.FileResponse(f)
async def main():
 app=web.Application();app.router.add_get('/rfb',sock);app.router.add_get('/{path:.*}',static)
 runner=web.AppRunner(app);await runner.setup();s=web.TCPSite(runner,'127.0.0.1',0);await s.start();port=s._server.sockets[0].getsockname()[1]
 try:
  def browser():
   options=Options();options.add_argument('-headless');options.binary_location=args.firefox
   options.set_preference('app.update.enabled',False)
   service=Service(executable_path=args.geckodriver,log_output=temp+'/geckodriver.log')
   driver=webdriver.Firefox(service=service,options=options)
   try:
    driver.get(f'http://127.0.0.1:{port}/index.html')
    WebDriverWait(driver,15).until(lambda d:d.find_elements(By.CSS_SELECTOR,'.noVNC_connected'))
    driver.find_element(By.TAG_NAME,'summary').click()
    def press(name):
     button=driver.find_element(By.XPATH,f'//button[normalize-space()="{name}"]')
     driver.execute_script("arguments[0].scrollIntoView({block:'center'})",button)
     button.click()
    press('a');press('ą');press('Tab')
    pad=driver.find_element(By.ID,'wf-pad')
    driver.execute_script("arguments[0].scrollIntoView({block:'center'})",pad)
    ActionChains(driver).move_to_element(pad).click_and_hold().move_by_offset(20,10).release().perform()
    press('Lewy klik');press('Prawy klik');press('Kółko ↓')
    press('Mysz WORLDIFACT 3D')
    WebDriverWait(driver,8).until(lambda d:d.find_elements(By.XPATH,'//button[@aria-label="F1 · button 1 · 2D reference hotspot"]'))
    press('F1 · button 1')
   finally:driver.quit()
  await asyncio.to_thread(browser)
  for sym in (97,0x01000105,0xff09):
   assert ('k',1,sym) in input_packets and ('k',0,sym) in input_packets,(sym,input_packets)
  assert input_packets.count(('k',1,0xff09))==2
  for mask in (0,1,4,16):
   assert any(p[0]=='m' and p[1]==mask and p[2]>320 for p in input_packets),(mask,input_packets)
  print('PASS Firefox and noVNC RFB 3.8 loopback: ASCII, Unicode, tab, touchpad movement, left/right mouse, wheel, model F1.')
 finally:await runner.cleanup()
asyncio.run(main())

