export function controls(togglePause){
  const held=new Set(), pressed={}, stick={x:0,y:0};
  const keys=new Set(['KeyA','KeyD','KeyW','KeyS','KeyJ','KeyK','KeyL','Space','KeyP','Escape']);
  window.addEventListener('keydown',e=>{
    if(!keys.has(e.code))return;e.preventDefault();held.add(e.code);
    if(!e.repeat && (e.code==='KeyP' || e.code==='Escape'))togglePause();
  });
  window.addEventListener('keyup',e=>held.delete(e.code));
  const clear=()=>{held.clear();for(const key in pressed)pressed[key]=false;stick.x=stick.y=0;};
  window.addEventListener('blur',clear);document.addEventListener('visibilitychange',()=>{if(document.hidden)clear();});
  document.querySelectorAll('[data-action]').forEach(button=>{
    const key=button.dataset.action;
    button.onpointerdown=e=>{button.setPointerCapture(e.pointerId);pressed[key]=true;button.classList.add('held');};
    button.onlostpointercapture=()=>{pressed[key]=false;button.classList.remove('held');};
  });
  const pad=document.querySelector('#stick'),knob=pad.firstElementChild;
  function drag(e){const box=pad.getBoundingClientRect();const x=(e.clientX-box.x-box.width/2)/(box.width*.4), y=(box.y+box.height/2-e.clientY)/(box.width*.4);
    const length=Math.max(1,Math.hypot(x,y));stick.x=x/length;stick.y=y/length;knob.style.transform='translate('+stick.x*26+'px,'+(-stick.y*26)+'px)';}
  pad.onpointerdown=e=>{pad.setPointerCapture(e.pointerId);drag(e);};
  pad.onpointermove=e=>{if(pad.hasPointerCapture(e.pointerId))drag(e);};pad.onlostpointercapture=()=>{stick.x=stick.y=0;knob.style.transform='';};
  let menu=false;
  return ()=>{
    const gamepad=Array.from(navigator.getGamepads?.()||[]).find(p=>p?.connected);
    const axis=i=>Math.abs(gamepad?.axes[i]||0)>.16?gamepad.axes[i]:0;
    const button=i=>gamepad?.buttons[i]?.pressed || false;
    if(button(9)&&!menu)togglePause();menu=button(9);
    return {move:Number(held.has('KeyD'))-Number(held.has('KeyA'))+stick.x+axis(0),
      lift:Number(held.has('KeyW'))-Number(held.has('KeyS'))+stick.y-axis(1),
      touch:held.has('KeyJ')||pressed.touch||button(2),pulse:held.has('KeyK')||pressed.pulse||button(3),
      guard:held.has('KeyL')||pressed.guard||button(6),dash:held.has('Space')||pressed.dash||button(0)};
  };
}
