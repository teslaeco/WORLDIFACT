"""Chromium review of desktop, emulated multi-touch and sampled Web Audio output."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import json, functools, threading, http.server, os
root=Path(__file__).resolve().parent
gallery=Path(os.environ.get('WORLDIFACT_GALLERY_ROOT',root.parents[2]/'public'/'test-unreal-worldifact'))
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
handler=functools.partial(Quiet,directory=str(gallery/'listening-room'))
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=os.environ.get('CHROME_BIN'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
 ctx=browser.new_context(viewport={'width':420,'height':820},has_touch=True,is_mobile=True)
 page=ctx.new_page()
 errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
 page.add_init_script("""(()=>{const original=AudioNode.prototype.connect;AudioNode.prototype.connect=function(dest,...rest){if(dest instanceof AudioDestinationNode){let a=this.context.createAnalyser();a.fftSize=4096;original.call(this,a);original.call(a,dest);window.auditAudio=a;return dest;}return original.call(this,dest,...rest);};})();""")
 page.goto('http://127.0.0.1:'+str(server.server_port)+'/');page.locator('button.key').first.wait_for()
 assert len(page.locator('button.key').all())==37
 def mid(n):
  b=page.locator('[data-note="'+str(n)+'"]').bounding_box();return {'x':b['x']+b['width']/2,'y':b['y']+b['height']*.85}
 page.locator('#enable').click();page.wait_for_timeout(150)
 cdp=ctx.new_cdp_session(page);notes=(49,52);points=[{**mid(n),'id':i+1} for i,n in enumerate(notes)]
 cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':points})
 page.wait_for_timeout(180);assert page.locator('.key.active').count()==2
 def rms():
  return page.evaluate("()=>{const a=window.auditAudio,d=new Float32Array(a.fftSize);a.getFloatTimeDomainData(d);return Math.sqrt(d.reduce((s,v)=>s+v*v,0)/d.length);}")
 chord=rms();assert chord>.005,chord
 cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
 assert page.locator('.key.active').count()==0
 page.keyboard.down('a');page.wait_for_timeout(165);assert page.locator('[data-note="60"]').evaluate("el=>el.classList.contains('active')")
 page.keyboard.up('a');page.locator('#stop').click();page.wait_for_timeout(420);silent=rms();assert silent<.0001,silent
 page.select_option('#patch','brass');assert page.locator('#cutoff').input_value()=='3600'
 page.keyboard.press('Tab');page.locator('#cutoff').focus();page.keyboard.press('ArrowRight');assert int(page.locator('#cutoff').input_value())>3600
 page.locator('#right').click();page.wait_for_timeout(450);offset=page.locator('#scroll').evaluate('el=>el.scrollLeft')
 assert offset>0 and page.evaluate('document.documentElement.scrollWidth===innerWidth')
 assert not errors,errors
 result={'browser':'Chromium with Web Audio and emulated touch','touch_notes':notes,'physical_note':60,'key_count':37,'chord_rms':chord,'rms_after_panic':silent,'preset_filter_test':True,'range_input_test':True,'mobile_scroll_pixels':offset,'page_errors':errors}
 (root/'station-validation.json').write_text(json.dumps(result,indent=2)+'\n');print(result)
 browser.close()
server.shutdown()
