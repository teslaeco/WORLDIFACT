const start=document.querySelector('#start'), status=document.querySelector('#status');
start.onclick=async()=>{
  start.disabled=true;
  status.textContent='Ładowanie postaci i sceny…';
  try {
    const {play}=await import('./scene.mjs');await play(message=>status.textContent=message);
    document.querySelector('#lobby').hidden=true;document.querySelector('#game').hidden=false;
  } catch(error) {
    console.error(error);status.textContent='Scena wymaga WebGL i połączenia do pobrania obu postaci. Możesz ponowić próbę.';start.disabled=false;
  }
};
