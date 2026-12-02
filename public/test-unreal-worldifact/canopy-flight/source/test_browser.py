"""Run against staged HTTP root with actual glTF, textures and Three.js dependencies."""
import argparse, json, time
from pathlib import Path
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser();p.add_argument('url');p.add_argument('--chromium',default='/usr/bin/chromium');p.add_argument('--result',type=Path,required=True)
args=p.parse_args()
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=args.chromium,headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
 page=browser.new_page(viewport={'width':800,'height':560},device_scale_factor=1)
 errs=[];warnings=[];failed=[]
 page.on('pageerror',lambda e:errs.append(str(e)))
 page.on('console',lambda m:warnings.append(m.text) if m.type=='error' else None)
 page.on('requestfailed',lambda r:failed.append(r.url))
 page.goto(args.url,wait_until='domcontentloaded');page.locator('#start-preview').click()
 page.wait_for_function('window.worldifactDiagnostics?.().state.ready',timeout=120000)
 page.wait_for_function('window.worldifactDiagnostics().frames>5 && window.worldifactDiagnostics().triangles > 190000',timeout=90000)
 d=page.evaluate('window.worldifactDiagnostics()')
 assert d['models']==5 and d['wing']['photosphere'] and d['wing']['brakeMorphs'] and d['pilot']['hasSkeleton']
 page.locator('#camera').click(timeout=20000)
 assert page.locator('#camera').inner_text()=='Kamera: filmowa'
 # Camera selection and pause UI are driven via real browser input.
 if not page.evaluate('window.worldifactDiagnostics().state.paused'):page.locator('#pause').click()
 assert page.evaluate('window.worldifactDiagnostics().state.paused')
 page.screenshot(path=str(args.result.parent/'flight-webgl.png'),timeout=20000)
 gl=page.evaluate("""()=>{let g=document.querySelector('canvas').getContext('webgl2');let e=g.getExtension('WEBGL_debug_renderer_info');return e?g.getParameter(e.UNMASKED_RENDERER_WEBGL):'WebGL 2';}""")
 assert not errs and not warnings and not failed, (errs,warnings,failed)
 args.result.write_text(json.dumps({'webgl_renderer':gl,'version':d['version'],'models':d['models'],'pilot_skeleton':d['pilot']['hasSkeleton'],'sky_loaded':d['wing']['photosphere'],'brake_deformation_installed':d['wing']['brakeMorphs'],'draw_calls':d['drawCalls'],'rendered_frame_triangles':d['triangles'],'camera_button':True,'pause_button':True,'physical_gamepad':False,'runtime_errors':errs,'failed_requests':failed},indent=2))
 browser.close()
