"""Live production test on an isolated display, temporary profile and standard input fixture."""
import json, os, sys,time,traceback
from pathlib import Path
from selenium import webdriver
from selenium.webdriver import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support.ui import WebDriverWait
opt=webdriver.FirefoxOptions();opt.binary_location='/usr/bin/firefox';opt.set_preference('webgl.disabled',False);opt.set_preference('webgl.force-enabled',True); opt.set_preference('gfx.webrender.software',True);opt.set_preference('webgl.enable-webgl2',True);opt.set_preference('dom.webgpu.enabled',False)
service=Service('/tmp/wf-browser-qa/geckodriver',port=4452,log_output='/tmp/wf-coast-check/gecko.log');driver=webdriver.Firefox(service=service,options=opt);driver.set_script_timeout(150);driver.set_page_load_timeout(150);driver.set_window_size(880,560)
el=lambda s:driver.find_element(By.CSS_SELECTOR,s)
wait=WebDriverWait(driver,100,poll_frequency=.7)
checks=[]
try:
 driver.get('https://worldifact.com/test-unreal-worldifact/coast-game.html?qa=1203');driver.execute_script("window.qaErrors=[];window.addEventListener('error',e=>qaErrors.push(String(e.message)));window.addEventListener('unhandledrejection',e=>qaErrors.push(String(e.reason)));const old=console.error;console.error=(...a)=>{qaErrors.push(a.join(' ').slice(0,220));old(...a);}")
 el('#start').click();wait.until(lambda d:d.execute_script("return !document.querySelector('#hud').hidden || document.querySelector('#progress').textContent.includes('could not')"));assert el('#hud').is_displayed(),('Failed start',el('#progress').text,driver.execute_script('return qaErrors'));checks.append('3D coastline loaded')
 wait.until(lambda d:el('#use').text=='Enter car');driver.save_screenshot('/tmp/wf-coast-check/coast.png');el('#use').click();wait.until(lambda d:el('#state').text=='Estuary GT');checks.append('on-screen interaction enters exported GT');driver.save_screenshot('/tmp/wf-coast-check/car.png')
 el('#use').click();wait.until(lambda d:el('#state').text=='On foot');checks.append('vehicle exit');el('#pause').click();wait.until(lambda d:el('#paused').is_displayed());el('#resume').click();wait.until(lambda d:not el('#paused').is_displayed());checks.append('pause and resume')
 # The hardware API is replaced only inside this fresh browser's test profile to verify Standard Gamepad event routing.
 driver.execute_script("window.qaPad={mapping:'standard',connected:true,index:0,axes:[0,0,0,0],buttons:Array.from({length:17},()=>({pressed:false,value:0}))};Object.defineProperty(navigator,'getGamepads',{value:()=>[qaPad],configurable:true});")
 wait.until(lambda d:el('#info').text=='Gamepad connected');driver.execute_script('qaPad.buttons[0]={pressed:true,value:1}');wait.until(lambda d:el('#state').text=='Estuary GT');driver.execute_script('qaPad.buttons[0]={pressed:false,value:0}');checks.append('standard gamepad A acquires the car')
 driver.execute_script('qaPad.buttons[7]={pressed:true,value:1}');wait.until(lambda d:'0 km/h' not in el('#info').text);checks.append('gamepad RT accelerates');driver.execute_script('qaPad.buttons[7]={pressed:false,value:0}');
 errors=driver.execute_script('return qaErrors');assets=driver.execute_script("return performance.getEntriesByType('resource').filter(e=>e.name.includes('coast')||e.name.includes('estuary')).map(e=>new URL(e.name).pathname)");assert not errors,errors
 print(json.dumps({'success':True,'checks':checks,'resources':assets,'errors':errors,'browser':driver.capabilities['browserVersion']},indent=2),flush=True)
except Exception as ex:
 print('FAILED',type(ex).__name__,str(ex),flush=True);print('UI',driver.execute_script("return {status:document.querySelector('#progress')?.textContent,state:document.querySelector('#state')?.textContent,use:document.querySelector('#use')?.textContent,errors:window.qaErrors}"),flush=True);driver.save_screenshot('/tmp/wf-coast-check/failure.png');raise
finally:driver.quit()
