import {attachLogin} from './native-login.js';
import {terrainPanel} from './native-terrain.js';
import {watchGpuReview} from './native-gpu.js';
import {a as StudioClient,l as terminal} from './blueprintClient-CphWx4T5.js';
import {neuralClient} from './neural-client.js';
import {creationStage} from './creation-stage.js';
import {N as catalog} from './main-C_bhyzv3.js';
import {supportedSolid,generateSolid} from './parametric.js';
import {readReferences,writeReferences} from './native-references.js';
const DRAFT='worldifact:homepage-generator:v21';
const $=id=>document.getElementById(id);
const terminalStates=new Set(['succeeded','failed','cancelled']);
async function readJSON(path){const r=await fetch(path,{credentials:'same-origin',cache:'no-store',redirect:'error',signal:AbortSignal.timeout(40000)});if(!r.ok||!r.headers.get('content-type')?.includes('application/json'))throw Error(r.status===401?'Zaloguj się, aby kontynuować.':`Nie udało się odczytać dostępności (${r.status}).`);return r.json();}
import {currentImageOffer,imageForPrompt,imageAlreadyPaid} from './prompt-reference.js';
import {selectSubject} from './subject-mask.js';
import {prepareImage} from './file-input.js';

import {makeMedia,clearMedia} from './media-modes.js';
const confirmedTerminal=(c,j)=>Boolean(c?.current&&j&&terminalStates.has(j.state)&&terminal(c.current.receipt.id,j));
const outputSize=(value)=>[1024,4096,8192].includes(Number(value))?Number(value):4096;
const profileKey=(owner,id)=>'worldifact:output-profile:'+owner+':'+id;
export async function bootstrap(){
 const old=$('prompt'),dock=$('wf-prompt-dock');if(!old||!dock||$('wf-native-generator'))return false;
 const initial=$('promptText')?.value||'';let saved={};try{saved=JSON.parse(localStorage.getItem(DRAFT)||'{}')}catch{}
 // The original animated homepage remains. Only the old form and its submit listeners are replaced.
 const form=document.createElement('form');form.id='prompt';form.dataset.native='v21';old.replaceWith(form);
 $('wf-live-studio')?.remove();dock.querySelector('.wf-plus')?.remove();document.body.classList.remove('wf-shop-checkout');
 const legacyLink=[...dock.querySelectorAll('a')].find(a=>a.textContent.includes('Otwórz pełny'));legacyLink?.remove();
 form.innerHTML=`<section id="wf-native-generator"><label for="promptText">Co dziś stworzymy?</label><div id="wf-v6-composer"><textarea id="promptText" maxlength="4000" placeholder="Opisz obiekt, jego części, materiały i wymiary. Możesz dołączyć obrazy referencyjne."></textarea><div id="wf-v6-toolbar"><button type="button" id="wf-native-add" title="Do 24 plików, łącznie 99 MB" aria-label="Dodaj załączniki referencyjne">+</button><div class="mode-tags"><button type="button" data-kind="object" aria-pressed="true">🧊 Model 3D</button><button type="button" data-kind="figurine" aria-pressed="false">🖨 Druk</button><button type="button" data-kind="terrain" aria-pressed="false">🌍 Mapa 3D</button><button type="button" data-kind="game" aria-pressed="false">🎮 Gra</button><button type="button" data-kind="film" aria-pressed="false">🎬 Film</button></div></div></div><p id="wf-native-quote" aria-live="polite">Sprawdzam dostępność…</p><div class="wf-native-actions"><a id="wf-native-login" href="/login?next=%2Fworld" hidden>Zaloguj się</a><button type="button" id="wf-native-refresh">Odśwież dostępność</button><button class="generate" id="wf-native-generate" type="submit" disabled>Generuj ✦</button></div><div id="wf-guidance-preview" hidden><p>Obraz użyty przez R6</p><img width="160" height="160" alt="Referencja wygenerowana z opisu"></div><input id="wf-native-files" type="file" accept="image/*,application/pdf,.pdf,video/mp4,video/webm,video/quicktime" multiple hidden><small id="wf-ref-count">0 / 24 · 99 MB łącznie</small><div id="wf-native-references"></div><a href="/worlds/earth/">Kosmos i Ziemia · TerraObserver</a><button type="button" id="wf-restore-guest" hidden>Dołącz zdjęcia zapisane przed zalogowaniem</button><section id="wf-reference-actions" hidden><a id="wf-codex-edition" hidden download>Pobierz dopracowany model z tej planszy</a><button type="button" id="wf-hull" hidden>Zbuduj z obrysów</button><p id="wf-hull-help" hidden>Przód i bok na jednolitym tle wyznaczają zewnętrzny kształt. Skala jest względna. Otwory i wnęki widoczne z jednej strony wymagają dalszego modelowania.</p><a id="wf-hull-download" hidden download="Worldifact-obrysy.glb">Pobierz bryłę z obrysów · GLB</a></section><section id="wf-local-output" hidden><p id="wf-local-caption"></p><div id="wf-local-preview"></div><a id="wf-local-file" download="WORLDIFACT.glb">Pobierz model GLB</a></section><section id="wf-media-output" hidden></section><section id="wf-native-terrain" hidden></section><button type="button" id="wf-native-reference-discard" hidden>Pomiń nieudany załącznik</button><details id="wf-advanced-options"><summary>Opcje zaawansowane</summary><div class="wf-native-settings"><label>Silnik modelu 3D<select id="wf-reconstruction-engine"><option value="auto">WORLDIFACT · automatyczny</option><option value="r6">WORLDIFACT R6 · jedno zdjęcie</option><option value="hull">WORLDIFACT · obrysy obiektu</option><option value="solid">WORLDIFACT · bryły parametryczne</option></select></label><p id="wf-reconstruction-note" aria-live="polite"></p><label>Detailing · szczegółowość geometrii<select id="wf-native-quality"><option value="hq">Szczegółowa</option><option value="full">Pełna geometria + detale</option><option value="basic">Uproszczona</option></select></label><input type="hidden" id="wf-native-model" value="auto"><label>Tekstury materiałów<select id="wf-native-texture"><option value="4096">4K</option><option value="8192">8K</option><option value="1024">1K</option></select></label></div><p>1K, 4K i 8K określają rozmiar nowych map detalu w pliku GLB. Oryginalne mapy kolorów zachowują rozdzielczość źródła.</p></details><p id="wf-native-status" role="status"></p><section id="wf-native-result" hidden><p id="wf-native-job"></p><div id="wf-native-preview"></div><section id="wf-native-gpu" aria-live="polite" hidden></section><div class="wf-native-actions"><button type="button" id="wf-native-recover">Sprawdź to zadanie</button><button type="button" id="wf-native-download" hidden>Pobierz GLB</button><button type="button" id="wf-native-new" hidden>Nowy model</button></div></section></section>`;
 $('promptText').value=saved.prompt||initial;
 $('wf-native-quality').value=['basic','hq','full'].includes(saved.quality)?saved.quality:'hq';
 $('wf-native-model').value=['auto','astra','sol','luna'].includes(saved.manual)?saved.manual:'auto';
 $('wf-native-texture').value=String(saved.textureMaxSize===2048?1024:outputSize(saved.textureMaxSize));
 let purpose=['object','figurine','terrain','game','film'].includes(saved.purpose)?saved.purpose:'object',photos=[],user=null,status=null,client=null,job=null,chosen=null,busy=false,refreshing=false,recovered=false,storageIssue=false,pollTimer=null,artifact=null,artifactId=null,viewerDispose=null,gpuDispose=null,epoch=0,submittedOwner=null,referenceOwner=null,referenceIssue=false;
 $('wf-reconstruction-engine').value=['r6','hull','solid'].includes(saved.engine)?saved.engine:'auto';
 const stage=creationStage($('wf-native-generator'));
 let draftAttempts=0,draftTimer=null,shownJob=null;
 const terrain=terrainPanel($('wf-native-terrain'),()=>sync());
 const reflectLogin=attachLogin(dock,()=>refresh());
 const isMedia=()=>purpose==='film'||purpose==='game';
 const statusText=s=>{const text=String(s||'');if(/Status checks are paused|Checking whether the server accepted/.test(text))return 'Generowanie trwa. Sprawdzam postęp tego samego zadania.';if(/points remain held|cost review|COST_GUARD/i.test(text))return 'Wykonawca zakończył pracę przed końcową oceną. Sprawdzam zapisany model.';return text};
 const message=(s,error=false)=>{const text=statusText(s);$('wf-native-status').textContent=text;$('wf-native-status').dataset.error=String(error&&!/Status checks are paused/.test(String(s)))};
 const referencePendingKey=()=>DRAFT+':reference-pending:'+(user?.id||'guest');
 const snapshot=()=>({engine:$('wf-reconstruction-engine').value,prompt:$('promptText').value,quality:$('wf-native-quality').value,manual:$('wf-native-model').value,textureMaxSize:Number($('wf-native-texture').value),purpose});
 const save=()=>{try{localStorage.setItem(DRAFT,JSON.stringify(snapshot()))}catch{}};

 let imageOffer=null,neuralDownload=null;
 const neural=neuralClient({owner:()=>user?.id||null,stage,notify:message,sync,
  clear(){if(neuralDownload){viewerDispose?.();viewerDispose=null;$('wf-native-preview').replaceChildren();neuralDownload=null} },
  async present(id,blob,url){if(neural.current?.id!==id)return;viewerDispose?.();neuralDownload=url;await displayBlob(blob,id);if(neural.current?.engine==='r6'){
     const box=document.createElement('section');box.setAttribute('aria-label','Widoki przewidziane przez model');
     for(const [key,label] of [['side','Bok'],['rear','Tył'],['top','Góra']]){
      const a=document.createElement('a');a.href='/api/studio/neural/jobs/'+id+'/'+key;a.download='worldifact-'+key+'.png';
      const img=document.createElement('img');img.src=a.href;img.alt=label;img.width=80;img.height=80;a.append(img,document.createTextNode(label));box.append(a);
     }$('wf-native-preview').append(box);
    }}
 });
 let localUrl=null,localDispose=null;
 function clearLocal(){
  localDispose?.();localDispose=null;
  if(localUrl)URL.revokeObjectURL(localUrl);localUrl=null;
  $('wf-local-preview').replaceChildren();$('wf-local-output').hidden=true;
 }
 function route(){
  const mode=$('wf-reconstruction-engine').value,count=photos.length;
  if(purpose==='terrain')return {hint:'Wybierz fragment terenu i włącz dane pomiarowe.'};
  if(mode==='solid'||(mode==='auto'&&!count)){
   if(count)return {hint:'Do geometrii z wymiarów użyj samego opisu. Przy zdjęciach wybierz tryb automatyczny.'};
   const hint='Bryły parametryczne WORLDIFACT. Przykłady: prostopadłościan 80 × 40 × 20 mm, kula 60 mm, walec 40 mm 70 mm lub tuleja 40 mm 25 mm 70 mm. Dla innych obiektów dodaj zdjęcie.';
   const prompt=$('promptText').value.trim();
   if (mode==='solid') return {method:supportedSolid(prompt)?'solid':null,hint};
   const geometric=prompt.replace(/(?:sześcian|szescian|kostka|prostopadłościan|prostopadloscian|cuboid|cube|box|tuleja|rura|tube|bushing|walec|cylinder|kula|sphere|mm|cm|m|[0-9.,×x\s])/gi,'');
   if(supportedSolid(prompt)&&!geometric) return {method:'solid',hint:'Bryła parametryczna z wymiarów · bez opłat.'};
   if(prompt.length<3) return {hint:'Wpisz opis modelu albo dołącz zdjęcie.'};
   if(!neural.capacity.available||!neural.capacity.engines?.includes('r6')) return {hint:'Rekonstrukcja R6 jest chwilowo niedostępna. Twój opis został zapisany.'};
   if(!imageOffer) return {hint:'Usługa obrazu z opisu chwilowo nie potwierdziła ceny lub dostępności. Możesz dodać własne zdjęcie.'};
   const paid=imageAlreadyPaid(user?.id,prompt);
   return {method:'prompt-r6',hint:paid?'Użyję zapisanego obrazu z tego opisu.':'Z opisu powstanie obraz referencyjny za '+imageOffer.points+' pkt, a z niego przybliżony model R6. Własne zdjęcie pomija etap tworzenia obrazu.'};
  }
  if(mode==='hull'||(mode==='auto'&&count>1)){
   const hasFaces=photos.some(p=>p.view==='front')&&photos.some(p=>p.view==='left'||p.view==='right');
   const labels={front:'przód',back:'tył',left:'lewy bok',right:'prawy bok'};
   const oriented=photos.filter(p=>labels[p.view]).map(p=>p.name+' ('+labels[p.view]+')');
   return {method:hasFaces?'hull':null,hint:'Obrysy WORLDIFACT. Oznacz przód i bok tego samego obiektu na jednolitym tle. Użyte ujęcia ('+oriented.length+' z '+count+'): '+(oriented.join(', ')||'brak')+'.'};
  }
  if(count!==1)return {hint:'R6 potrzebuje jednego zdjęcia obiektu.'};
  const ready=neural.capacity.available&&neural.capacity.engines?.includes('r6');
  return {method:ready?'r6':null,hint:ready?'R6 użyje obrazu '+photos[0].name+(photos[0].masked?' z zaznaczonym obrysem.':'.')+' Kształt pochodzi z pikseli tego obrazu. Eksperymentalna siatka 48³ przybliża pojedynczy obiekt. Niewidoczne strony są przewidywane. Na zdjęciu sceny zaznacz obiekt.':'Własny wykonawca R6 jest teraz niedostępny. Zachowaliśmy referencję w tej przeglądarce.'};
 }
 let hullUrl=null,guestDraft=[];
 $('wf-restore-guest').onclick=async()=>{if(!user||busy||refreshing)return;const owner=user.id;busy=true;sync();try{const existing=await readReferences('');if(existing.length+photos.length>24)throw Error('Usuń część zdjęć przed dołączeniem poprzedniego zestawu.');
  await changeReferences([...photos,...existing]);if(user?.id===owner){await writeReferences('',[]);guestDraft=[];message('Dołączono zdjęcia zapisane przed zalogowaniem.')}}catch(e){message(e.message,true)}finally{busy=false;sync()}};

 const codexFile='7af1baac0ef09b4191c5934cff0ebdbb67b3c52ef35390e543760e9ca6a802b2';
 const preparedCodex='05331d2c32c9e832941ea50f986217443890d19a0f559eba7bb202fddb9a730c';
 function resetHull(){if(hullUrl)URL.revokeObjectURL(hullUrl);hullUrl=null;$('wf-hull-download').hidden=true}
 const previouslyChecked=new WeakSet();
 async function recognizeLegacy(p){
  if(p.originalSha||previouslyChecked.has(p))return;previouslyChecked.add(p);
  try{const raw=Uint8Array.from(atob(p.dataUrl.split(',')[1]),c=>c.charCodeAt(0));
   const hex=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),v=>v.toString(16).padStart(2,'0')).join('');
   if(hex===preparedCodex&&photos.includes(p)){p.originalSha=codexFile;sync()}
  }catch{}
 }
 $('wf-hull').onclick=async()=>{if(busy)return;const current=snapshot(),refs=photos;busy=true;sync();resetHull();
  try{message('Łączę obrysy i przygotowuję mapę detalu…');const {fromSilhouettes}=await import('./silhouette.js');const blob=await fromSilhouettes(refs,current.quality,outputSize(current.textureMaxSize));if(photos!==refs)return;
   hullUrl=URL.createObjectURL(blob);const a=$('wf-hull-download');a.href=hullUrl;a.hidden=false;message('Gotowa bryła z obrysów przodu i boku.');
  }catch(e){message(e.message,true)}finally{busy=false;sync()}
 };
 function sync(){
  const s=snapshot(),choice=route();
  $('wf-native-login').hidden=!!user;
  $('wf-native-quote').textContent=choice.hint;
  const outstanding=client?.current&&!confirmedTerminal(client,job);
  $('wf-native-generate').disabled=busy||refreshing||referenceIssue||!!outstanding||!choice.method||(['r6','prompt-r6'].includes(choice.method)&&!!user&&!recovered);
  $('wf-restore-guest').hidden=!user||!guestDraft.length;$('wf-restore-guest').disabled=busy||refreshing;const media=isMedia();
  const exact=photos.length===1&&photos[0].originalSha===codexFile&&purpose==='object';
  const hull=photos.some(p=>p.view==='front')&&photos.some(p=>['left','right'].includes(p.view))&&purpose==='object';
  $('wf-reference-actions').hidden=!exact&&!hull;$('wf-hull').hidden=$('wf-hull-help').hidden=!hull;$('wf-hull').disabled=busy||refreshing||referenceIssue;
  const edition=$('wf-codex-edition');edition.hidden=!exact;if(exact){const grade=({1024:'1K',4096:'4K',8192:'8K'})[s.textureMaxSize]||'4K';edition.href='/world/models/editions-20261118/codex-'+grade+'.glb';edition.textContent='Pobierz gotową mysz Codex z tej planszy · '+grade+' GLB'}
  $('wf-media-output').hidden=!media;$('wf-advanced-options').hidden=media;
  $('wf-native-generate').textContent=media?(purpose==='film'?'Utwórz film':'Utwórz grę'):confirmedTerminal(client,job)?'Generuj nowy model ✦':'Generuj ✦';
  if(!media&&['r6','prompt-r6'].includes(choice.method)) {
   $('wf-native-generate').textContent=!user?'Generuj · zaloguj się':choice.method==='prompt-r6'&&!imageAlreadyPaid(user.id,s.prompt)?'Generuj · obraz '+imageOffer.points+' pkt':'Generuj model';
  }
  const measured=purpose==='terrain'&&terrain.active;$('wf-native-terrain').hidden=purpose!=='terrain';
  if(media){
   $('wf-native-quote').textContent=purpose==='film'?'Intro do gry · montaż klatek referencyjnych z ruchem kamery i podpisami ·':'Grywalny prototyp zbierania kryształów · klawiatura i dotyk · opis i referencje ustalają scenerię ·';
   $('wf-native-generate').disabled=busy||refreshing||referenceIssue||s.prompt.trim().length<3;$('wf-native-result').hidden=true;
  }else if(measured){
   $('wf-native-quote').textContent='Fragment z pomiarów Copernicus · Współrzędne i poziom jakości określają siatkę. Opis i załączniki służą do trybu AI.';
   $('wf-native-generate').disabled=busy;$('wf-native-result').hidden=true;
  }else if(job){$('wf-native-result').hidden=false}
  const supportsNeural=['object','figurine'].includes(purpose);
  const selector=$('wf-reconstruction-engine'),note=$('wf-reconstruction-note');
  selector.parentElement.hidden=note.hidden=!supportsNeural;
  note.textContent=choice.method==='r6'&&!user?'Zaloguj się, aby uruchomić R6 na swoim koncie.':'';
  note.hidden=note.hidden||!note.textContent;
  if(neural.current&&!media&&!measured){
   $('wf-native-result').hidden=false;$('wf-native-job').textContent='Zadanie '+neural.current.id+' · '+(neural.current.engine==='r6'?'WORLDIFACT 8B R6':neural.current.engine==='pixal'?'Pixal3D':'TRELLIS.2');
   $('wf-native-download').hidden=!neuralDownload;$('wf-native-new').hidden=!!neural.pending;
  }
  if(neural.pending)$('wf-native-generate').disabled=true;
  selector.disabled=busy||!!neural.pending;
  for(const id of ['promptText','wf-native-add','wf-native-quality','wf-native-model','wf-native-texture'])$(id).disabled=busy;
  $('wf-native-refresh').disabled=refreshing||busy;$('wf-native-add').disabled=refreshing||busy;
  $('wf-native-reference-discard').hidden=!referenceIssue;$('wf-native-reference-discard').disabled=busy||refreshing;
  $('wf-native-references').querySelectorAll('button,select').forEach(e=>e.disabled=busy||refreshing);
  form.querySelectorAll('[data-kind]').forEach(b=>{b.disabled=busy||!!neural.pending;b.setAttribute('aria-pressed',String(b.dataset.kind===purpose))});
 }
 function showJob(j){
  if(shownJob!==j.id){clearTimeout(draftTimer);draftAttempts=0;shownJob=j.id}
  job=j;
  if(!terminalStates.has(j.state))stage.running(({pending:'Przyjmuję zlecenie…',queued:'Model czeka na wykonanie…',building:'Blender buduje geometrię i materiały…',generating:'Tworzę model na podstawie Twojego opisu…'})[j.state]||'Generowanie trwa…',false,j);
  else if(j.state==='succeeded'&&artifactId!==j.id)stage.running('Pobieram model 3D…',false,{state:'succeeded'});
  else if(j.state!=='failed'&&artifactId!==j.id)stage.reset();
  $('wf-native-result').hidden=false;$('wf-native-job').textContent=`Zadanie ${j.id} · ${j.state}`;
  $('wf-native-download').hidden=j.state!=='succeeded'&&artifactId!==j.id;$('wf-native-new').hidden=!terminalStates.has(j.state)||!terminal(client?.current?.receipt.id,j);
  message(j.state==='succeeded'?'Plik został wygenerowany. Obejrzyj geometrię i materiały przed zaakceptowaniem jakości.':j.detail||j.state,j.state==='failed');sync();
  if(j.state==='failed'&&artifactId===j.id){$('wf-native-job').textContent='Zadanie '+j.id+' · model gotowy do pobrania · ocena jakości niedokończona';message('Blender zapisał model. Możesz go obejrzeć i pobrać. Automatyczna ocena jakości została przerwana.');}
  else if(j.state==='failed')void loadDraft(j.id);
  clearTimeout(pollTimer);if(!terminalStates.has(j.state)&&!j.reconciliationRequired)pollTimer=setTimeout(()=>void recover(),7000);
 }
 let draftLoading=null;
 async function loadDraft(id){
  if(artifactId===id||draftLoading===id)return;draftLoading=id;
  const owner=user?.id;
  try{
   const r=await fetch('/api/studio/drafts/'+id+'/model',{credentials:'same-origin',cache:'no-store'});
   if(r.status===404){if(job?.id===id)stage.reset();if(++draftAttempts<4&&job?.id===id){clearTimeout(draftTimer);draftTimer=setTimeout(()=>void loadDraft(id),12000)}return}
   if(!r.ok||r.headers.get('x-worldifact-review')!=='incomplete'){if(job?.id===id)stage.reset();return}
   const blob=await r.blob();if(user?.id!==owner||job?.id!==id)return;
   viewerDispose?.();artifact=blob;artifactId=id;stage.running('Wczytuję zapisany model…',false,{state:'succeeded'});$('wf-native-download').hidden=false;
   $('wf-native-job').textContent='Zadanie '+id+' · model gotowy do pobrania · ocena jakości niedokończona';
   message('Blender zapisał model. Możesz go obejrzeć i pobrać. Automatyczna ocena jakości została przerwana.');
   await displayBlob(blob,id);
  }catch{if(job?.id===id)stage.reset()}finally{if(draftLoading===id)draftLoading=null}
 }
 async function displayBlob(blob,id){
  const host=document.createElement('div');$('wf-native-preview').replaceChildren(host);
  let dispose;try{const {mountViewer}=await import('./native-viewer.js');dispose=await mountViewer(host,blob)}catch{try{const {mountGeometryPreview}=await import('./native-geometry-preview.js');dispose=await mountGeometryPreview(host,blob)}catch{host.textContent='Model możesz pobrać poniżej.'}}
  if(job?.id!==id&&neural.current?.id!==id){dispose?.();return}
  viewerDispose=dispose;stage.model(Boolean(dispose));
  try{
   const {artifactDetail}=await import('./artifact-detail.js');
   const measured=await artifactDetail(blob);
   if(measured&&(job?.id===id||neural.current?.id===id)&&host.isConnected){const report=document.createElement('p');report.textContent=measured;host.append(report)}
  }catch{/* A readable model can still use unsupported metadata. */}
 }
 async function recover(){if(!client?.current||busy)return;try{showJob(await client.poll());if(job.state==='succeeded'&&!isMedia())await showArtifact()}catch(e){message(e.message,true);clearTimeout(pollTimer);if(client?.current&&!terminalStates.has(job?.state)){pollTimer=setTimeout(()=>void recover(),Number.isFinite(e.retryAt)?Math.max(1000,e.retryAt-Date.now()):10000)}}}
 let exportJob=null,exportPending=null;
 function showArtifact(){if(exportPending&&exportJob===job?.id)return exportPending;const key=job?.id;exportJob=key;exportPending=loadArtifact().finally(()=>{if(exportJob===key)exportPending=null});return exportPending}
 async function loadArtifact(){if(artifactId===job?.id&&artifact)return artifact;const id=job?.id,c=client;if(!id||job.state!=='succeeded')return;
  let blob=await c.artifact('model');if(client!==c||job?.id!==id)return;
  let profile=null;try{profile=JSON.parse(localStorage.getItem(profileKey(user.id,id))||'null')}catch{}
  if(profile){
   message('Przygotowuję GLB i mapy detalu '+profile.size+' × '+profile.size+' px…');
   try{
    const [{finishGlb},{surfaceMap}]=await Promise.all([import('./finish.js'),import('./web-surface.js')]);let raw=new Uint8Array(await blob.arrayBuffer());
    if(profile.detail==='full'){const {refineStaticMesh}=await import('./detail-mesh.js');raw=refineStaticMesh(raw)}
    const bytes=await finishGlb(raw,profile.size,surfaceMap);blob=new Blob([bytes],{type:'model/gltf-binary'});
    if(client!==c||job?.id!==id)return;message('Gotowy GLB · mapa detalu '+profile.size+' × '+profile.size+' px.');
   }catch(e){if(client!==c||job?.id!==id)return;message('Dostępny jest GLB źródłowy. Wybrany eksport nie został ukończony: '+e.message,true)}
  }
  if(client!==c||job?.id!==id)return;artifact=blob;artifactId=id;viewerDispose?.();gpuDispose?.();const panel=$('wf-native-gpu');panel.hidden=true;panel.replaceChildren();gpuDispose=watchGpuReview(panel,c.current?.receipt,(profile?.detail==='basic'?'basic':'hq'),()=>client===c&&job?.id===id);
  await displayBlob(blob,id);return blob;
 }
 async function refresh(){
  if(refreshing)return;refreshing=true;const turn=++epoch;sync();
  try{const session=await readJSON('/api/account/session');if(turn!==epoch)return;const next=session.user&&typeof session.user.id==='string'?session.user:null;
   reflectLogin(next);neural.switchOwner(next?.id||null);
   if(next?.id!==user?.id){$('wf-guidance-preview').hidden=true;$('wf-guidance-preview').querySelector('img').removeAttribute('src');clearLocal();clearMedia($('wf-media-output'));user=next;stage.reset();clearTimeout(draftTimer);recovered=false;client=null;storageIssue=false;job=null;artifact=null;artifactId=null;viewerDispose?.();viewerDispose=null;clearTimeout(pollTimer);$('wf-native-result').hidden=true;}
   const owner=user?.id||'';if(referenceOwner!==owner){photos=[];referenceIssue=localStorage.getItem(referencePendingKey())==='1';if(referenceIssue)message('Poprzednie dodawanie lub zmiana referencji nie zostały potwierdzone. Dodaj plik ponownie albo jawnie pomiń nieudaną zmianę.',true);renderReferences();const restored=await readReferences(owner);if(turn!==epoch)return;photos=restored;guestDraft=owner?await readReferences(''):[];referenceOwner=owner;renderReferences();}
   const [,offer]=await Promise.all([neural.check(),currentImageOffer()]);if(turn!==epoch)return;imageOffer=offer;
   if(user&&!recovered){if(!client){const owner=user.id;client=new StudioClient(localStorage,fetch,()=>owner);storageIssue=true;client.restore();storageIssue=false;}if(storageIssue)throw Error('Zapisane potwierdzenie zadania jest nieczytelne. Nowe zlecenie jest zablokowane do wyjaśnienia stanu.');await client.recoverCurrent();if(client.current&&!neural.current){try{showJob(await client.poll());if(job.state==='succeeded'&&!isMedia())await showArtifact()}catch(error){if(!Number.isFinite(error.retryAt))throw error;stage.running('Sprawdzam zapisane zadanie…');clearTimeout(pollTimer);pollTimer=setTimeout(()=>void recover(),Math.max(1000,error.retryAt-Date.now()))}}recovered=true;}else if(!user)recovered=false;
   if(neural.current&&!neuralDownload&&!['failed','missing'].includes(neural.current.state))void neural.poll();
   return true;
  }catch(e){status=null;recovered=false;message(e.message,true);return false}finally{refreshing=false;sync()}
 }
 form.addEventListener('submit',async e=>{
  e.preventDefault();e.stopImmediatePropagation();if(busy||$('wf-native-generate').disabled)return;
  if(isMedia()){busy=true;sync();message(purpose==='film'?'Montuję film…':'Buduję planszę…');try{await makeMedia($('wf-media-output'),purpose,$('promptText').value.trim(),photos);message(purpose==='film'?'Film jest gotowy do pobrania.':'Gra jest gotowa do uruchomienia i pobrania.')}catch(e){message(e.message,true)}finally{busy=false;sync()}return}
  if(purpose==='terrain'&&terrain.active){
    busy=true;sync();message('Pobieram i sprawdzam dane wysokościowe…');
    try{await terrain.generate(snapshot().quality==='basic'?'basic':'hq');message('Gotowa mapa. Przewyższenie zmienia podgląd, a GLB zachowuje wysokości 1×.')}catch(err){message(err.message,true)}finally{busy=false;sync()}return;
  }
  const choice=route();
  if(choice.method==='hull'||choice.method==='solid'){
   const settings=snapshot(),refs=photos,owner=user?.id;busy=true;sync();clearLocal();
   try{
    const blob=choice.method==='solid'?await generateSolid(settings.prompt,settings.quality):
      await (await import('./silhouette.js')).fromSilhouettes(refs,settings.quality,outputSize(settings.textureMaxSize));
    if(user?.id!==owner||refs!==photos)return;
    localUrl=URL.createObjectURL(blob);$('wf-local-file').href=localUrl;
    $('wf-local-caption').textContent=choice.method==='solid'?'Geometria parametryczna WORLDIFACT · wymiary zapisane w metrach.':'Geometria WORLDIFACT z obrysów · skala względna.';
    $('wf-local-output').hidden=false;
    try{const {mountViewer}=await import('./native-viewer.js');localDispose=await mountViewer($('wf-local-preview'),blob)}catch{message('Model GLB jest gotowy do pobrania.')}
   }catch(error){message(error.message,true)}finally{busy=false;sync()}return;
  }
  const engine=choice.method;
  if(engine==='r6'||engine==='prompt-r6'){
   if(!user){save();$('wf-native-login').click();return}
   clearLocal();
   if(!user||referenceIssue||neural.pending||client?.current&&!confirmedTerminal(client,job))return;
   busy=true;sync();clearTimeout(pollTimer);clearTimeout(draftTimer);
   try{if(client?.current)await client.dismissCurrent();job=null;artifact=null;artifactId=null;viewerDispose?.();gpuDispose?.();$('wf-native-gpu').hidden=true;$('wf-native-preview').replaceChildren();
    const s=snapshot(),owner=user.id;save();
    let photo=photos[0];
    if(engine==='prompt-r6'){
     photo=await imageForPrompt(owner,s.prompt.trim(),imageOffer,message,()=>user?.id===owner);
     $('wf-guidance-preview').querySelector('img').src=photo.dataUrl;$('wf-guidance-preview').hidden=false;
    }else{$('wf-guidance-preview').hidden=true;}
    if(user?.id===owner)await neural.start({engine:'r6',prompt:s.prompt.trim()||'Rekonstrukcja z obrazu',detail:s.quality,size:s.textureMaxSize,photo:photo.dataUrl});
   }catch(err){message(err.message,true)}finally{busy=false;sync()}return;
  }
  message(choice.hint,true);
 });
 $('wf-native-reference-discard').onclick=()=>{if(busy||refreshing)return;try{localStorage.removeItem(referencePendingKey());referenceIssue=false;message('Nieudana zmiana została pominięta. Sprawdź widoczne referencje przed generowaniem.');sync()}catch(e){message(e.message,true)}};
 $('wf-native-add').onclick=()=>$('wf-native-files').click();
 async function changeReferences(next){
  clearLocal();const owner=user?.id||'';referenceIssue=true;localStorage.setItem(referencePendingKey(),'1');await writeReferences(owner,next);
  if(owner!==(user?.id||''))throw Error('Konto zmieniło się podczas zapisu referencji. Odśwież dostępność.');
  localStorage.removeItem(referencePendingKey());referenceIssue=false;photos=next;referenceOwner=owner;renderReferences();save();
 }
 async function addFiles(files){
  if(!files.length)return;while(refreshing)await new Promise(r=>setTimeout(r,60));
  if(busy){message('Trwa inne działanie. Dodaj plik po jego zakończeniu.',true);return}try{
  if(!files.length)return;referenceIssue=true;localStorage.setItem(referencePendingKey(),'1');if(photos.length+files.length>24||photos.reduce((s,p)=>s+p.originalBytes,0)+files.reduce((s,f)=>s+f.size,0)>99000000)throw Error('Możesz dodać do 24 załączników o łącznym rozmiarze 99 MB.');
  busy=true;sync();const owner=user?.id||'';const batch=[];for(const file of files){try{batch.push(await prepareImage(file,snapshot().textureMaxSize))}catch(e){throw Error(file.name+' · '+e.message)}}if((user?.id||'')!==owner)throw Error('Konto zmieniło się podczas dodawania plików.');await changeReferences([...photos,...batch]);if(!$('promptText').value.trim())$('promptText').value='Odtwórz obiekt z załączonych referencji.';
  message('Obrazy zapisane w tej przeglądarce dla tego konta. Odświeżenie strony ich nie usuwa.');
 }catch(e){message(e.message,true)}finally{busy=false;sync()}}
 $('wf-native-files').onchange=e=>{const files=[...e.target.files];e.target.value='';void addFiles(files)};
 const composer=$('wf-v6-composer');composer.addEventListener('dragover',e=>{if(e.dataTransfer.types.includes('Files'))e.preventDefault()});
 composer.addEventListener('drop',e=>{if(e.dataTransfer.files.length){e.preventDefault();void addFiles([...e.dataTransfer.files])}});
 $('promptText').addEventListener('paste',e=>{const files=[...(e.clipboardData?.files||[])];if(files.length){e.preventDefault();void addFiles(files)}});
 
 function renderReferences(){
  $('wf-ref-count').textContent=photos.length+' / 24 · '+(photos.reduce((n,p)=>n+p.originalBytes,0)/1000000).toFixed(1)+' / 99 MB';const root=$('wf-native-references');root.replaceChildren();resetHull();photos.forEach((p,i)=>{void recognizeLegacy(p);
   const box=document.createElement('div'),img=document.createElement('img'),select=document.createElement('select'),b=document.createElement('button');img.src=p.dataUrl;img.alt=p.name;
   select.setAttribute('aria-label','Widok referencji '+p.name);
   for(const [v,label] of Object.entries({other:'Inny / plansza',front:'Przód',back:'Tył',left:'Lewy bok',right:'Prawy bok',detail:'Detal'}))select.add(new Option(label,v));select.value=p.view;
   select.onchange=async()=>{if(busy||refreshing)return;busy=true;sync();try{await changeReferences(photos.map((p,j)=>j===i?{...p,view:select.value}:p))}catch(e){select.value=p.view;message(e.message,true)}finally{busy=false;sync()}};
   b.type='button';b.textContent='Usuń';b.setAttribute('aria-label','Usuń '+p.name);
   b.onclick=async()=>{if(busy||refreshing)return;busy=true;sync();try{await changeReferences(photos.filter((_,j)=>j!==i))}catch(e){message(e.message,true)}finally{busy=false;sync()}};
   const mask=document.createElement('button');mask.type='button';mask.textContent='Zaznacz obiekt';
   mask.onclick=async()=>{if(busy||refreshing)return;const owner=user?.id;busy=true;sync();
    try{const result=await selectSubject(p);if(result&&owner===user?.id)await changeReferences(photos.map((item,j)=>j===i?result:item));}
    catch(error){message(error.message,true)}finally{busy=false;sync()}};
   const label=document.createElement('span');label.textContent=p.name+(p.masked?' · obrys wybrany':'');box.append(img,label,mask,select,b);root.append(box);
  });
 }
 form.addEventListener('input',()=>{save();sync()});form.addEventListener('change',()=>{save();sync()});
 form.querySelectorAll('[data-kind]').forEach(b=>b.onclick=()=>{clearLocal();if(isMedia()&&purpose!==b.dataset.kind)clearMedia($('wf-media-output'));purpose=b.dataset.kind;if(isMedia()||purpose==='terrain'&&terrain.active)stage.reset();else if(job)showJob(job);message('');save();sync()});
 $('wf-native-refresh').onclick=()=>void refresh();$('wf-native-recover').onclick=()=>neural.current?void neural.poll():void recover();
 $('wf-native-new').onclick=async()=>{if(neural.current&&!neural.pending){neural.dismiss();stage.reset();$('wf-native-result').hidden=true;message('Możesz utworzyć kolejny model.');sync();return}if(busy||!job||!terminalStates.has(job.state))return;try{busy=true;await client.dismissCurrent();stage.reset();clearTimeout(draftTimer);job=null;artifact=null;artifactId=null;viewerDispose?.();viewerDispose=null;gpuDispose?.();gpuDispose=null;$('wf-native-gpu').hidden=true;$('wf-native-preview').replaceChildren();$('wf-native-result').hidden=true;message('Możesz przygotować następny model. Poprzednie potwierdzenie zachowano.');}catch(e){message(e.message,true)}finally{busy=false;await refresh();sync()}};
 $('wf-native-download').onclick=async()=>{if(neuralDownload){const a=document.createElement('a');a.href=neuralDownload;a.download='worldifact-'+neural.current.id+'.glb';a.click();return}try{const blob=artifactId===job?.id&&artifact?artifact:await showArtifact();if(!blob)return;const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`worldifact-${job.id}.glb`;a.click();setTimeout(()=>URL.revokeObjectURL(url),60000)}catch(e){message(e.message,true)}};
 for(const a of document.querySelectorAll('a[href*="login"]')){const u=new URL(a.href,location.href);if(u.origin===location.origin){u.searchParams.set('next','/world');a.href=u.pathname+u.search;}}
 sync();await refresh();return true;
}
if(typeof document!=='undefined'){const run=()=>setTimeout(()=>void bootstrap().catch(e=>{const p=document.getElementById('wf-native-status');if(p)p.textContent=e.message}),0);if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',run,{once:true});else run();}



// Display the verified imports for this gallery asset inside the existing Cloud Studio section.
async function showWorldifactOracleResult() {
  const section = document.getElementById('cloud');
  if (!section || section.querySelector('#wf-oracle-tools')) return;
  const atlas = '/worlds/earth/atlas/';
  const response = await fetch(atlas + 'native/oracle.json', {cache: 'no-cache'});
  if (!response.ok) return;
  const report = await response.json();
  if (!report.geometry || !report.usd || !report.luau) return;
  const box = document.createElement('div');
  box.id = 'wf-oracle-tools';
  const title = document.createElement('h3');
  title.textContent = 'Coupé SOWA na Oracle';
  const stats = document.createElement('p');
  const full = (report.geometry.source_bytes / 1e6).toFixed(1).replace('.', ',');
  const mobile = (report.geometry.delivery_bytes / 1e6).toFixed(1).replace('.', ',');
  stats.textContent = 'Blender i Godot otworzyły pełne i mobilne wydanie. ' +
    report.geometry.delivery_triangles.toLocaleString('pl-PL') + ' trójkątów w obu wersjach. Plik mobilny ma ' +
    mobile + ' MB, pełny ' + full + ' MB. NVIDIA OpenUSD odczytał ' + report.usd.resolved_maps + ' map materiałów z pakietu USDZ.';
  const studio = document.createElement('p');
  studio.textContent = 'Luau sprawdził indeksy siatki w ' + report.luau.parts +
    ' częściach pakietu glTF do Roblox Studio. Test importu w edytorze Roblox pozostaje otwarty.';
  box.append(title, stats, studio);
  const links = [['Porównaj z oryginalnym zdjęciem','native/comparison/motoryzacja.webp'],
    ['Obróć model 3D','?model=motoryzacja'],['Pobierz do Roblox Studio','native/coupe-studio.zip'],
    ['Pobierz USDZ','native/coupe.usdz'],['Wynik kontroli','native/oracle.json']];
  for (const [label, path] of links) {
    const link = document.createElement('a');
    link.textContent = label;
    link.href = atlas + path;
    link.className = 'chip';
    box.append(link, ' ');
  }
  const anchor = section.querySelector('.cloud-head');
  if (anchor && !section.querySelector('#wf-oracle-tools')) anchor.after(box);
}
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', () => showWorldifactOracleResult().catch(() => {}), {once:true});
} else {
  showWorldifactOracleResult().catch(() => {});
}
