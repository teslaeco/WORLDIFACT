'use strict';
(() => {
  const lamp=document.querySelector('#lamp'),selector=document.querySelector('#mode'),image=document.querySelector('#still'),canvas=document.querySelector('#live'),msg=document.querySelector('#message');
  let on=true,scene=null,available=true;
  const paint=()=>{
    const live=selector.value==='live'&&!!scene;
    canvas.hidden=!live;image.hidden=live;
    image.src=on?'lit.jpg':'unlit.jpg';image.alt=on?'Stół krojczy z zapaloną świecą':'Ten sam stół po zgaszeniu świecy';
    lamp.setAttribute('aria-pressed',String(on));lamp.textContent=on?'Zgaś świecę':'Zapal świecę';
    msg.textContent=(on?'Świeca zapalona':'Świeca zgaszona')+(available?'':' · Podgląd z pracowni');
    if(scene){scene.setLit(on);scene.setShown(live);}
  };
  lamp.addEventListener('click',()=>{on=!on;paint();});selector.addEventListener('change',paint);
  import('./candle-live.js').then(({buildCandle})=>{scene=buildCandle(canvas);paint();}).catch(()=>{available=false;selector.value='studio';selector.querySelector('[value="live"]').disabled=true;paint();});
  paint();
})();
