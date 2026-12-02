const start=document.getElementById('start'),status=document.getElementById('progress');
start.addEventListener('click',async()=>{
 start.disabled=true;status.textContent='Loading the coastal survey…';
 try{const {launch}=await import('./world.mjs');await launch(msg=>{status.textContent=msg;});document.getElementById('cover').hidden=true;document.getElementById('hud').hidden=false;}
 catch(error){status.textContent='The coast could not load. Check your connection and WebGL, then retry.';console.error(error);start.disabled=false;}
});
