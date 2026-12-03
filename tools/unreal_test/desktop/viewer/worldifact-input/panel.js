import UI from '../app/ui.js';
import {releaseCapture} from '../core/util/events.js';

const dock = document.createElement('details');
dock.id = 'wf-input';
dock.innerHTML = '<summary>WORLDIFACT · Mysz i klawiatura</summary><div id="wf-body"><div id="wf-pad">Touchpad · przesuń palcem</div><div class="wf-row" id="wf-tools"></div><div id="wf-keys"></div><div id="wf-model"></div></div>';
document.body.append(dock);
const aim = document.createElement('div');
aim.id = 'wf-aim';
aim.hidden = true;
document.body.append(aim);
const keys = dock.querySelector('#wf-keys');
const tools = dock.querySelector('#wf-tools');
const pad = dock.querySelector('#wf-pad');
const model = dock.querySelector('#wf-model');
let point, gesture, shift = false, symbols = false;
let viewer, loading = false, generation = 0;
const canvas = () => document.querySelector('#noVNC_container canvas');
const active = () => UI.connected && UI.rfb && !UI.rfb.viewOnly && dock.open && !document.hidden;
function button(parent, label, callback) {
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'wf-key'; b.textContent = label;
  b.addEventListener('click', event => {if (event.isTrusted && active()) callback();});
  parent.append(b);
  return b;
}
function pos(dx=0,dy=0) {
  const target=canvas();
  if (!active() || !target) return;
  const r=target.getBoundingClientRect();
  if (!r.width || !r.height) return;
  if (!point) point={x:r.width/2, y:r.height/2};
  point.x=Math.max(0,Math.min(r.width-1,point.x+dx));
  point.y=Math.max(0,Math.min(r.height-1,point.y+dy));
  const coords={clientX:r.left+point.x,clientY:r.top+point.y,bubbles:true,cancelable:true};
  Object.assign(aim.style,{left:coords.clientX+'px',top:coords.clientY+'px'});
  aim.hidden=false;
  return {target,coords};
}
function move(dx,dy) {
  const p=pos(dx,dy);
  if (p) p.target.dispatchEvent(new MouseEvent('mousemove',p.coords));
}
function click(which) {
  const p=pos();
  if (!p) return;
  p.target.dispatchEvent(new MouseEvent('mousedown',{...p.coords,button:which,buttons:which===2?2:1}));
  try {p.target.dispatchEvent(new MouseEvent('mouseup',{...p.coords,button:which,buttons:0}));}
  finally {if(document.captureElement===p.target)releaseCapture();}
}
function wheel(ticks) {
  const p=pos();
  if(p) p.target.dispatchEvent(new WheelEvent('wheel',{...p.coords,deltaY:Math.sign(ticks)*70}));
}
function send(sym) {if(active()) UI.rfb.sendKey(sym);}
function row(parent) {const r=document.createElement('div');r.className='wf-row';parent.append(r);return r;}
function drawKeys() {
  keys.replaceChildren();
  const rows = symbols ? ['!@#$%^&*()','-_=+[]{}',";:'\"/?,.",'<>|~`\\'] :
    ['1234567890','qwertyuiop','asdfghjkl','zxcvbnm','ąćęłńóśźż'];
  for(const chars of rows) {
    const r=row(keys);
    for(const ch of chars) {
      const glyph=shift?ch.toUpperCase():ch;
      button(r,glyph,()=>{const cp=glyph.codePointAt(0);send(cp<=255?cp:0x01000000+cp);if(shift){shift=false;drawKeys();}});
    }
  }
  const r=row(keys);
  button(r,'Shift',()=>{shift=!shift;drawKeys();}).setAttribute('aria-pressed',String(shift));
  button(r,symbols?'ABC':'@#+',()=>{symbols=!symbols;drawKeys();});
  for(const [name,sym] of [['Spacja',32],['Tab',0xff09],['⌫',0xff08],['Enter',0xff0d]])
    button(r,name,()=>send(sym));
}
drawKeys();
button(tools,'Lewy klik',()=>click(0));button(tools,'Prawy klik',()=>click(2));
button(tools,'Kółko ↑',()=>wheel(-1));button(tools,'Kółko ↓',()=>wheel(1));
button(tools,'Klawisze',()=>{keys.hidden=!keys.hidden;});
const fkeys=[0xff09,0xff1b,0xff08,0xff51,0xff53,0xff0d];
function action({controlId:id,kind,phase,value}) {
  if(!active()) return;
  if(kind==='joystick') {if(phase==='move'||phase==='start') move(value.x*16,-value.y*16);return;}
  if(kind==='encoder'){if(phase==='change')wheel(value);return;}
  if(phase!=='press')return;
  if(id==='primary-click')click(0);
  else if(id==='secondary-click')click(2);
  else if(id==='toggle-keyboard')keys.hidden=!keys.hidden;
  else if(/^button-[1-6]$/.test(id))send(fkeys[Number(id.slice(-1))-1]);
}
button(tools,'Mysz WORLDIFACT 3D',async()=>{
  if(viewer){viewer.destroy();viewer=null;return;}
  if(loading)return;
  loading=true; const revision=generation;
  try {
    const {mountCreatorViewer}=await import('./viewer/creator-viewer.js');
    if(!active() || revision!==generation)return;
    model.replaceChildren();
    const result=await mountCreatorViewer({container:model,onControl:action});
    if(!active()||revision!==generation)result.destroy(); else viewer=result;
  } catch {model.textContent='Model niedostępny. Touchpad pozostaje aktywny.';}
  finally {loading=false;}
});
pad.addEventListener('pointerdown',e=>{
  if(!active()||!e.isTrusted||!e.isPrimary)return;
  e.preventDefault();pad.setPointerCapture(e.pointerId);
  gesture={id:e.pointerId,x:e.clientX,y:e.clientY};
});
pad.addEventListener('pointermove',e=>{
  if(!e.isTrusted||!gesture||gesture.id!==e.pointerId)return;
  move((e.clientX-gesture.x)*1.6,(e.clientY-gesture.y)*1.6);
  gesture.x=e.clientX;gesture.y=e.clientY;
});
for(const event of ['pointerup','pointercancel','lostpointercapture']) pad.addEventListener(event,()=>{gesture=null;});
function clear(){
  generation++;gesture=null;point=null;aim.hidden=true;shift=false;drawKeys();
  if(viewer){viewer.destroy();viewer=null;}
}
dock.addEventListener('toggle',()=>{if(!dock.open)clear();});
document.addEventListener('visibilitychange',()=>{if(document.hidden)clear();});
new MutationObserver(()=>{if(!UI.connected){dock.open=false;clear();}})
  .observe(document.documentElement,{attributes:true,attributeFilter:['class']});
