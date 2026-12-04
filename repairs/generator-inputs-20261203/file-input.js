async function sourceFor(file){
 const kind=(file.type||'').toLowerCase(),extension=file.name.split('.').pop().toLowerCase();
 if(kind==='application/pdf'||extension==='pdf'){
  const pdf=await import('/world/assets/reference-reader/pdf.min.mjs?v=modules-2');
  pdf.GlobalWorkerOptions.workerSrc='/world/assets/reference-reader/pdf.worker.min.mjs?v=modules-2';
  const doc=await pdf.getDocument({data:new Uint8Array(await file.arrayBuffer()),isEvalSupported:false,disableFontFace:true,useSystemFonts:true}).promise;
  try{const page=await doc.getPage(1),v=page.getViewport({scale:1}),view=page.getViewport({scale:Math.min(3,2048/Math.max(v.width,v.height))}),canvas=document.createElement('canvas');canvas.width=Math.ceil(view.width);canvas.height=Math.ceil(view.height);await page.render({canvasContext:canvas.getContext('2d'),viewport:view}).promise;return {source:canvas,w:canvas.width,h:canvas.height,note:'strona 1/'+doc.numPages,close(){canvas.width=0}}}finally{await doc.destroy()}
 }
 const u=URL.createObjectURL(file);
 if(kind.startsWith('video/')||['mp4','webm','mov'].includes(extension)){
  const v=document.createElement('video');v.preload='auto';v.muted=true;v.playsInline=true;
  const wait=(event)=>new Promise((res,rej)=>{const done=fn=>()=>{clearTimeout(timer);v.removeEventListener(event,ok);v.removeEventListener('error',fail);fn()};const ok=done(res),fail=done(()=>rej(Error('Nie można odczytać kadru wideo.')));const timer=setTimeout(fail,15000);v.addEventListener(event,ok,{once:true});v.addEventListener('error',fail,{once:true})});
  const close=()=>{v.pause();v.removeAttribute('src');v.load();URL.revokeObjectURL(u)};
  try{const ready=wait('loadeddata');v.src=u;await ready;const t=Number.isFinite(v.duration)?Math.min(1,v.duration*.35):0;if(t>.01){const seek=wait('seeked');v.currentTime=t;await seek}return {source:v,w:v.videoWidth,h:v.videoHeight,note:'kadr '+t.toFixed(1)+' s',close}}catch(e){close();throw e}
 }
 try{const im=new Image();im.src=u;await im.decode();return {source:im,w:im.naturalWidth,h:im.naturalHeight,note:'',close:()=>URL.revokeObjectURL(u)}}catch{URL.revokeObjectURL(u);throw Error('Plik nie jest obsługiwanym obrazem, PDF-em ani filmem.')}
}
export function encodeReference(canvas) {
 const context = canvas.getContext('2d');
 const pixels = context.getImageData(0,0,canvas.width,canvas.height).data;
 let alpha = false;
 for (let i=3; i<pixels.length; i+=4) if (pixels[i]<255) { alpha=true; break; }
 let working = canvas;
 for (let attempt=0; attempt<12; attempt++) {
  if (alpha && attempt===0) {
   const png=working.toDataURL('image/png');
   if (png.length<1900000) return png;
  }
  const url=working.toDataURL(alpha?'image/webp':'image/jpeg',Math.max(.65,.91-attempt*.035));
  if (url.length<1900000) return url;
  const next=document.createElement('canvas');
  next.width=Math.max(1,Math.round(working.width*.86)); next.height=Math.max(1,Math.round(working.height*.86));
  next.getContext('2d').drawImage(canvas,0,0,next.width,next.height); working=next;
 }
 throw Error('Nie udało się przygotować obrazu do wysłania.');
}

export async function prepareImage(file,textureMaxSize){
 const s=await sourceFor(file);
 try{
  if(!s.w||!s.h)throw Error('Brak obrazu w pliku.');
  const ratio=Math.min(1,2048/Math.max(s.w,s.h)),c=document.createElement('canvas');
  c.width=Math.max(1,Math.round(s.w*ratio));c.height=Math.max(1,Math.round(s.h*ratio));
  c.getContext('2d').drawImage(s.source,0,0,c.width,c.height);
  const dataUrl=encodeReference(c);
  const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await file.arrayBuffer())),v=>v.toString(16).padStart(2,'0')).join('');
  return {originalSha:sha,name:file.name.slice(0,s.note?92:120)+(s.note?' · '+s.note:''),view:'other',dataUrl,textureMaxSize,originalBytes:file.size};
 }finally{s.close()}
}
