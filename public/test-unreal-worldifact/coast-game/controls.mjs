import {radialStick} from '../pilot-flight/input.mjs';
import {cap} from './simulation.mjs';
const signal=(buttons,index)=>buttons?.[index]?.value || (buttons?.[index]?.pressed?1:0);
export class CoastControls {
 constructor(actions){
  this.actions=actions;this.held=new Set();this.recentPad=null;this.lastButtons=null;
  this.sticks={move:{x:0,y:0},look:{x:0,y:0}};this.pointer={x:0,y:0};this.enabled=true;
  const keys={KeyE:'use',KeyF:'pulse',KeyC:'dive',Escape:'pause',KeyP:'pause'};
  this.reset=()=>{this.held.clear();this.lastButtons=null;this.recentPad=null;this.pointer={x:0,y:0};for(const id in this.sticks)this.sticks[id]={x:0,y:0};};
  window.addEventListener('blur',()=>{this.reset();actions.cancel();});
  document.addEventListener('visibilitychange',()=>{if(document.hidden){this.reset();actions.cancel();}});
  window.addEventListener('keydown',e=>{if(e.ctrlKey||e.metaKey||e.altKey)return;if(keys[e.code]&&!e.repeat){if(this.enabled||keys[e.code]==='pause')actions[keys[e.code]]();}
    if(!this.enabled)return;if(e.code.startsWith('Arrow')||e.code==='Space')e.preventDefault();this.held.add(e.code);});
  window.addEventListener('keyup',e=>this.held.delete(e.code));
  for (const [id,stick] of Object.entries(this.sticks)){
   const pad=document.getElementById(id),thumb=pad.querySelector('span');let active=null;
   const position=e=>{const r=pad.getBoundingClientRect(),radius=r.width*.36;const rawX=(e.clientX-r.left-r.width/2)/radius,rawY=(e.clientY-r.top-r.height/2)/radius;const length=Math.max(1,Math.hypot(rawX,rawY));this.sticks[id]={x:rawX/length,y:rawY/length};thumb.style.transform=`translate(${rawX/length*radius}px,${rawY/length*radius}px)`;};
   const release=e=>{if(e.pointerId!==active)return;active=null;this.sticks[id]={x:0,y:0};thumb.style.transform='';};
   pad.addEventListener('pointerdown',e=>{if(active!==null)return;active=e.pointerId;pad.setPointerCapture(active);position(e);});
   pad.addEventListener('pointermove',e=>{if(e.pointerId===active)position(e);});
   for(const type of ['pointerup','pointercancel','lostpointercapture'])pad.addEventListener(type,release);
  }
  const viewport=document.getElementById('viewport');let dragging=null;
  viewport.addEventListener('pointerdown',e=>{if(!this.enabled||e.button!==0)return;dragging=e.pointerId;viewport.setPointerCapture(dragging);});
  viewport.addEventListener('pointermove',e=>{if(e.pointerId===dragging){this.pointer.x+=cap(e.movementX,-100,100)*.005;this.pointer.y-=cap(e.movementY,-100,100)*.005;}});
  viewport.addEventListener('lostpointercapture',()=>{dragging=null;});
  for(const key of ['use','dive','pulse','pause'])document.getElementById(key).addEventListener('click',()=>actions[key]());
 }
 sample(){
  const pads=navigator.getGamepads?.()||[];const pad=Array.from(pads).find(p=>p?.connected && p.mapping==='standard');
  const buttons=pad?Array.from({length:17},(_,i)=>signal(pad.buttons,i)>.5):null;
  if(pad?.index===this.recentPad && this.lastButtons && buttons)for(const [i,name] of [[0,'use'],[1,'dive'],[2,'pulse'],[9,'pause']])if(buttons[i]&&!this.lastButtons[i]&&(this.enabled||name==='pause'))this.actions[name]();
  this.recentPad=pad?.index??null;this.lastButtons=buttons;
  const left=radialStick(pad?.axes[0],pad?.axes[1]),right=radialStick(pad?.axes[2],pad?.axes[3]);
  const down=(k)=>this.held.has(k)?1:0;
  let side=left.x+this.sticks.move.x+down('KeyD')-down('KeyA'),forward=-left.y-this.sticks.move.y+down('KeyW')-down('KeyS');
  const length=Math.max(1,Math.hypot(side,forward));side/=length;forward/=length;
  return {side,forward,lookX:cap(right.x+this.sticks.look.x+down('ArrowRight')-down('ArrowLeft'),-1,1),lookY:cap(-right.y-this.sticks.look.y+down('ArrowUp')-down('ArrowDown'),-1,1),sprint:down('ShiftLeft')||buttons?.[10],rise:down('Space')||buttons?.[5],gas:signal(pad?.buttons,7),brake:signal(pad?.buttons,6),pad:!!pad};
 }
}
