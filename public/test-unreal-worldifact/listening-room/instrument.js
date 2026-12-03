'use strict';
(() => {
  const byId = id => document.getElementById(id);
  const keys = new Map();
  const held = new Map();
  const voices = new Map();
  const sounding = new Set();
  const settings = {
    tide: {wave:'triangle', second:'sine', detune:7, attack:.050, q:.85, cutoff:2100, release:.65},
    brass:{wave:'sawtooth', second:'sawtooth', detune:-5, attack:.018, q:1.3, cutoff:3600, release:.25},
    reed: {wave:'square', second:'triangle', detune:3, attack:.025, q:2.1, cutoff:1350, release:.40}
  };
  const noteNames=['C','C♯','D','D♯','E','F','F♯','G','G♯','A','A♯','B'];
  const noteLabel = n => noteNames[n%12]+(Math.floor(n/12)-1);
  let ctx,filter,master,compressor,octave=60;
  const status=message => {byId('status').textContent=message;};
  const patch=()=>settings[byId('patch').value];
  function sound() {
    if(!ctx) {
      const Context=window.AudioContext||window.webkitAudioContext;
      if(!Context) throw new Error('Ta przeglądarka nie udostępnia Web Audio.');
      ctx=new Context();
      filter=ctx.createBiquadFilter();filter.type='lowpass';
      compressor=ctx.createDynamicsCompressor();
      compressor.threshold.value=-12;compressor.ratio.value=4;
      master=ctx.createGain();filter.connect(compressor);compressor.connect(master);master.connect(ctx.destination);
      filter.frequency.value=+byId('cutoff').value;filter.Q.value=patch().q;
      master.gain.value=+byId('volume').value/140;
    }
    if(ctx.state==='suspended') ctx.resume().catch(()=>status('Dotknij klawisza ponownie, by uruchomić dźwięk.'));
  }
  byId('enable').addEventListener('click',async()=>{try{sound();await ctx.resume();if(ctx.state==='running'){byId('enable').hidden=true;status('Dźwięk włączony. Dotknij klawisza.');}}catch(error){status(error.message);}});
  function voice(n) {
    sound();
    const shape=patch(),now=ctx.currentTime,env=ctx.createGain();
    env.gain.value=0;env.gain.setValueAtTime(0,now);env.gain.linearRampToValueAtTime(.145,now+shape.attack);
    env.gain.exponentialRampToValueAtTime(.098,now+shape.attack+.11);env.connect(filter);
    const generators=[shape.wave,shape.second].map((type,i)=>{
      const osc=ctx.createOscillator();osc.type=type;osc.frequency.value=440*Math.pow(2,(n-69)/12);osc.detune.value=i?shape.detune:0;
      osc.connect(env);osc.start(now);return osc;
    });
    const v={env,osc:generators};
    sounding.add(v);
    let ends=0;
    for(const osc of generators)osc.onended=()=>{osc.disconnect();if(++ends===2){env.disconnect();sounding.delete(v);}};
    return v;
  }
  function release(source,instant=false) {
    if(!held.has(source)) return;
    const n=held.get(source);held.delete(source);
    if([...held.values()].includes(n)) return;
    const v=voices.get(n);voices.delete(n);keys.get(n)?.classList.remove('active');
    if(!v) return;
    const t=ctx.currentTime, tail=instant?.018:+byId('release').value;
    if(v.env.gain.cancelAndHoldAtTime) v.env.gain.cancelAndHoldAtTime(t);
    else {const current=v.env.gain.value;v.env.gain.cancelScheduledValues(t);v.env.gain.setValueAtTime(current,t);}
    v.env.gain.linearRampToValueAtTime(0,t+tail);
    for(const osc of v.osc)osc.stop(t+tail+.015);
  }
  function press(source,n) {
    if(held.get(source)===n)return;
    release(source);
    if(!keys.has(n))return;
    try {if(!voices.has(n))voices.set(n,voice(n));}
    catch(error){status(error.message);return;}
    held.set(source,n);keys.get(n).classList.add('active');status('Grasz: '+[...voices.keys()].sort((a,b)=>a-b).map(noteLabel).join(' · '));
  }
  function panic() {
    for(const source of [...held.keys()]) release(source,true);
    if(ctx){const t=ctx.currentTime;for(const v of sounding){v.env.gain.cancelScheduledValues(t);v.env.gain.setTargetAtTime(0,t,.004);for(const osc of v.osc)osc.stop(t+.025);}}
    status('Nuty wygaszone.');
  }
  const sharpY=Math.min(...window.SplotKeyMap.filter(k=>k.sharp).map(k=>k.y));
  for(const k of window.SplotKeyMap) {
    const btn=document.createElement('button');btn.type='button';btn.className='key'+(k.sharp?' sharp':'');
    const y=k.sharp?k.y:sharpY;
    Object.assign(btn.style,{left:k.x*100+'%',top:y*100+'%',width:k.w*100+'%',height:(k.y+k.h-y)*100+'%'});
    btn.dataset.note=k.note;btn.setAttribute('aria-label',noteLabel(k.note));
    btn.addEventListener('keydown',e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();e.stopPropagation();if(!e.repeat)press('button-'+k.note,k.note);}});
    btn.addEventListener('keyup',e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();e.stopPropagation();release('button-'+k.note);}});
    btn.addEventListener('click',e=>{if(e.detail===0){const id=Symbol();press(id,k.note);setTimeout(()=>release(id),180);}});
    btn.addEventListener('blur',()=>release('button-'+k.note));
    byId('keys').append(btn);keys.set(k.note,btn);
  }
  const photo=byId('photo'),activePointers=new Set();
  function pointerNote(e) {
    const key=document.elementFromPoint(e.clientX,e.clientY)?.closest('.key');
    if(key)press('p'+e.pointerId,+key.dataset.note);else release('p'+e.pointerId);
  }
  photo.addEventListener('pointerdown',e=>{if(!e.target.closest('.key'))return;e.preventDefault();activePointers.add(e.pointerId);photo.setPointerCapture(e.pointerId);pointerNote(e);});
  photo.addEventListener('pointermove',e=>{if(activePointers.has(e.pointerId))pointerNote(e);});
  for(const event of ['pointerup','pointercancel','lostpointercapture']){
    photo.addEventListener(event,e=>{activePointers.delete(e.pointerId);release('p'+e.pointerId);});
  }
  const physical={'a':0,'w':1,'s':2,'e':3,'d':4,'f':5,'t':6,'g':7,'y':8,'h':9,'u':10,'j':11,'k':12};
  window.addEventListener('keydown',e=>{
    if(e.altKey||e.ctrlKey||e.metaKey||e.target.closest('select,input,textarea')||e.repeat)return;
    const k=e.key.toLowerCase();
    if(Object.hasOwn(physical,k)){e.preventDefault();press('k'+e.code,octave+physical[k]);}
    else if(k==='z'||k==='x'){octave=Math.max(48,Math.min(72,octave+(k==='x'?12:-12)));status('Klawiatura komputera od '+noteLabel(octave));}
    else if(k===' '&&!e.target.closest('button')){e.preventDefault();panic();}
  });
  window.addEventListener('keyup',e=>release('k'+e.code));
  window.addEventListener('blur',panic);document.addEventListener('visibilitychange',()=>{if(document.hidden)panic();});
  function applyControls() {
    const freq=+byId('cutoff').value,tail=+byId('release').value,volume=+byId('volume').value;
    byId('cutoff-out').textContent=(freq/1000).toLocaleString('pl',{maximumFractionDigits:2})+' kHz';
    byId('release-out').textContent=tail.toLocaleString('pl')+' s';byId('volume-out').textContent=volume+'%';
    if(ctx){filter.frequency.setTargetAtTime(freq,ctx.currentTime,.018);filter.Q.value=patch().q;master.gain.setTargetAtTime(volume/140,ctx.currentTime,.018);}
  }
  ['cutoff','release','volume'].forEach(id=>byId(id).addEventListener('input',applyControls));
  byId('patch').addEventListener('change',()=>{panic();byId('cutoff').value=patch().cutoff;byId('release').value=patch().release;applyControls();status('Wybrana barwa: '+byId('patch').selectedOptions[0].textContent);});
  byId('stop').addEventListener('click',panic);
  for(const [id,sign] of [['left',-1],['right',1]])byId(id).addEventListener('click',()=>byId('scroll').scrollBy({left:sign*byId('scroll').clientWidth*.72,behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'instant':'smooth'}));
  applyControls();
})();
