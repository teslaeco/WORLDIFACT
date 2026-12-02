const fallbackProof=document.getElementById('preview-proof')?.outerHTML||'';

const start=document.getElementById('start-preview');
start.addEventListener('click',async()=>{start.disabled=true;document.getElementById('loadcount').textContent='0 / 5 modeli';try{await import('./flight.mjs');}catch(error){const box=document.getElementById('loading');if(!box.querySelector('h2')?.textContent.includes('przeglądarka')){box.innerHTML='<h2>Podgląd nie uruchomił się</h2><p>WebGL lub zależności sceny są niedostępne.</p><a href="./">Otwórz gotowe rendery</a>'+fallbackProof;}console.error('WORLDIFACT_PILOT_PREVIEW_FAILED',error);}});

