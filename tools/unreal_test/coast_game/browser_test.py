"""Exercise the real gallery modules/assets in a standalone Chromium context."""
import asyncio, json, os
from pathlib import Path
from aiohttp import web
from playwright.async_api import async_playwright

here = Path(__file__).resolve().parent
workspace = here.parent

async def main():
 app=web.Application()
 async def resolve(request):
  rel=request.match_info['path']
  if '..' in Path(rel).parts:return web.Response(status=404)
  for folder in [here/'site',workspace/'transport-assets/stage',workspace/'publication/site',workspace/'publication/public-gallery-20261202']:
   item=folder/rel
   if item.is_file():
    if item.suffix in {'.gz','.mjs'}:
     return web.Response(body=item.read_bytes(),content_type='application/octet-stream' if item.suffix=='.gz' else 'text/javascript')
    return web.FileResponse(item)
  return web.Response(status=404)
 app.router.add_get('/test-unreal-worldifact/{path:.*}',resolve)
 runner=web.AppRunner(app);await runner.setup();server=web.TCPSite(runner,'127.0.0.1',0);await server.start();port=server._server.sockets[0].getsockname()[1]
 errors=[];bad=[];resources=[]
 try:
  async with async_playwright() as p:
   browser=await p.chromium.launch(executable_path='/tmp/worldifact-pilot-browser/opt/google/chrome/chrome',args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']);page=await browser.new_page(viewport={'width':800,'height':500},has_touch=True)
   page.on('pageerror',lambda err: errors.append(str(err)))
   page.on('console',lambda msg: errors.append(msg.text) if msg.type=='error' else None)
   def record(response):
    resources.append(response.url.split('/')[-1]);
    if response.status>=400:bad.append([response.status,response.url.split('/')[-1]])
   page.on('response',record)
   await page.goto(f'http://127.0.0.1:{port}/test-unreal-worldifact/coast-game.html');await page.get_by_role('button',name='Enter the coast').click()
   await page.locator('#hud').wait_for(state='visible',timeout=110000)
   await page.locator('#info').get_by_text('Lighthouse headland').wait_for(timeout=30000)
   await page.screenshot(path=str(here/'actual-gameplay.jpg'),type='jpeg',quality=87,timeout=45000)
   assert await page.locator('#use').inner_text()=='Enter car';await page.locator('#use').tap();await page.locator('#state').get_by_text('Estuary GT').wait_for(timeout=30000)
   await page.locator('#use').tap(); await page.locator('#state').get_by_text('On foot').wait_for(timeout=30000)
   await page.keyboard.press('p');await page.locator('#paused').wait_for(state='visible');await page.locator('#resume').tap();await page.locator('#paused').wait_for(state='hidden')
   stick=page.locator('#move');box=await stick.bounding_box();await page.mouse.move(box['x']+box['width']/2,box['y']+box['height']/2);await page.mouse.down();await page.mouse.move(box['x']+box['width']/2,box['y']+box['height']*.12);assert await stick.locator('span').evaluate('(el)=>el.style.transform')!='';await page.mouse.up();assert await stick.locator('span').evaluate('(el)=>el.style.transform')==''
   print(json.dumps({'renderer':'Chromium ANGLE SwiftShader WebGL2','assets':resources,'pageErrors':errors,'httpErrors':bad,'checks':['coast draws','onscreen car entry and exit','keyboard pause / touch resume','pointer stick deflection and release']},indent=2));assert not errors and not bad
   await browser.close()
 finally: await runner.cleanup()
asyncio.run(main())
