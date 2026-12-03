/* WORLDIFACT — Ogród o świcie. Authored gameplay; no authentication data. */
import * as THREE from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {GamepadInput,neutralInput,mergeFlightInput,updateThrottle} from './input.mjs';

const $=id=>document.getElementById(id), mobile=matchMedia('(pointer:coarse)').matches;
const base='/review/ogrod-o-swicie/assets/'; const seed=20261202;
const pilotAsset='/test-unreal-worldifact/models/pilot-candidate/pilot-seated.glb';
const controller=new GamepadInput();let controllerInput=neutralInput(),cameraYaw=0,cameraPitch=0;
// Authored wing line endpoints sit 4.8 m below its origin; harness risers are 1.4 m above ground.
const wingLineDrop=4.8, harnessRiserHeight=1.4, wingFlightHeight=wingLineDrop+harnessRiserHeight;
let rng=seed; const rand=()=>((rng=Math.imul(rng,1664525)+1013904223>>>0)/4294967296);
const clamp=THREE.MathUtils.clamp, lerp=THREE.MathUtils.lerp;
const state={phase:6,day:1,x:0,z:-54,y:30,heading:Math.PI,speed:17,bank:0,time:0,flight:0,throttle:.65,gate:0,score:0,landings:0,distance:0,paused:false,landT:0,peak:0,quality:mobile?'mobile':'high',ready:false};
const keys={},target=new THREE.Vector3(),desired=new THREE.Vector3(),dir=new THREE.Vector3();
const startPos={x:0,z:13};
const fallbackProof=document.getElementById('preview-proof')?.outerHTML||'';
let renderer;
try{ renderer=new THREE.WebGLRenderer({antialias:true,powerPreference:'high-performance'}); }
catch(e){$('loading').innerHTML='<h2>Ta przeglądarka nie uruchomiła grafiki 3D</h2><p>Spróbuj w aktualnym Chrome lub Firefox z włączonym WebGL.</p><a href="./">Wróć do podglądu i modeli</a>'+fallbackProof;throw e; }
renderer.setSize(innerWidth,innerHeight);renderer.setPixelRatio(Math.min(devicePixelRatio,mobile?1.4:1.75));renderer.outputColorSpace=THREE.SRGBColorSpace;
renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=1.05;
renderer.shadowMap.enabled=!mobile;renderer.shadowMap.type=THREE.PCFShadowMap;
document.body.prepend(renderer.domElement);
const scene=new THREE.Scene();scene.background=new THREE.Color('#a5bdc6');scene.fog=new THREE.FogExp2('#b8c5bb',.00165);
const camera=new THREE.PerspectiveCamera(54,innerWidth/innerHeight,.1,2400);
const ambient=new THREE.HemisphereLight('#b9d1e6','#72704b',2.1);scene.add(ambient);
const sun=new THREE.DirectionalLight('#fff0cb',3.3);sun.position.set(-80,85,-110);sun.castShadow=true;sun.shadow.mapSize.set(mobile?1024:2048,mobile?1024:2048);
Object.assign(sun.shadow.camera,{left:-48,right:48,top:48,bottom:-48,near:1,far:300});sun.shadow.normalBias=.035;sun.shadow.bias=-.0002;scene.add(sun,sun.target);
const sky=new THREE.Mesh(new THREE.SphereGeometry(2000,24,16),new THREE.ShaderMaterial({side:THREE.BackSide,depthWrite:false,uniforms:{top:{value:new THREE.Color('#658ba7')},bottom:{value:new THREE.Color('#ecdec0')}},vertexShader:'varying vec3 v;void main(){v=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',fragmentShader:'uniform vec3 top;uniform vec3 bottom;varying vec3 v;void main(){float h=pow(max(normalize(v).y,0.),.65);gl_FragColor=vec4(mix(bottom,top,h),1.);}'}));scene.add(sky);
const terrainHeight=(x,z)=>{const plains=Math.sin(x*.008)*2.1+Math.cos(z*.009)*1.6+Math.sin((x+z)*.021)*.7;const ridge=Math.max(0,Math.abs(x)-160)*.055+Math.max(0,-z-310)*.045;return plains+ridge;};
const geom=new THREE.PlaneGeometry(2300,2300,190,190);geom.rotateX(-Math.PI/2);
const pos=geom.attributes.position,cols=[];for(let i=0;i<pos.count;i++){const x=pos.getX(i),z=pos.getZ(i);pos.setY(i,terrainHeight(x,z));const c=new THREE.Color().setHSL(.16+.025*Math.sin(x*.02+z*.017),.28,.34+.055*Math.sin(x*.018)*Math.cos(z*.022));cols.push(c.r,c.g,c.b);}geom.setAttribute('color',new THREE.Float32BufferAttribute(cols,3));geom.computeVertexNormals();
const grassMat=new THREE.MeshStandardMaterial({color:'#a1a982',vertexColors:true,roughness:.93});const ground=new THREE.Mesh(geom,grassMat);ground.receiveShadow=true;scene.add(ground);
const textureLoader=new THREE.TextureLoader();
function tex(name,repeat=1,color=false){const t=textureLoader.load(base+name);t.wrapS=t.wrapT=THREE.RepeatWrapping;t.repeat.set(repeat,repeat);t.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());if(color)t.colorSpace=THREE.SRGBColorSpace;return t;}
grassMat.map=tex('meadow-color-'+(mobile?'1024':'2048')+'.jpg',230,true);grassMat.normalMap=tex('meadow-normal-'+(mobile?'1024':'2048')+'.jpg',230);grassMat.normalScale.set(.5,.5);grassMat.roughnessMap=tex('meadow-roughness-'+(mobile?'1024':'2048')+'.jpg',230);
const mat=(color,roughness=.8,metalness=0)=>new THREE.MeshStandardMaterial({color,roughness,metalness});
function box(w,h,d,m,x,y,z,parent=scene){const o=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),m);o.position.set(x,y,z);o.castShadow=o.receiveShadow=true;parent.add(o);return o;}
function bar(a,b,r,m,parent=scene,sides=8){const delta=new THREE.Vector3().subVectors(b,a),o=new THREE.Mesh(new THREE.CylinderGeometry(r,r,delta.length(),sides),m);o.position.copy(a).lerp(b,.5);o.quaternion.setFromUnitVectors(new THREE.Vector3(0,1,0),delta.normalize());o.castShadow=true;parent.add(o);return o;}
const plaster=mat('#d9d8c6'),wood=mat('#725537'),slate=mat('#3f4948'),windowMat=mat('#607f87',.19,.25),metal=mat('#363e3b',.42,.65);
const home=new THREE.Group();home.position.set(-17,terrainHeight(-17,17),17);scene.add(home);
box(12,5.6,8,plaster,0,2.8,0,home);box(12.5,.25,8.5,slate,0,5.71,0,home);
for(const side of [-1,1])for(const x of [-4.6,-2.3,2.3,4.6])for(const y of [1.65,4.1]){box(1.38,1.47,.12,wood,x,y,side*4.03,home);box(1.22,1.30,.13,windowMat,x,y,side*4.10,home);box(.055,1.32,.15,plaster,x,y,side*4.17,home);box(1.48,.08,.28,plaster,x,y-.75,side*4.15,home);}
box(1.2,2.3,.14,wood,0,1.15,-4.05,home);box(.08,.14,.08,metal,.43,1.14,-4.17,home);
for(let i=0;i<17;i++){const x=-10+i*.65,z=11;box(.5,.055,.7,mat('#8c8a77'),x,terrainHeight(x,z)+.02,z);}
for(let i=0;i<14;i++){const x=7,z=25-i*2.7,y=terrainHeight(x,z);box(.14,1.18,.14,wood,x,y+.59,z);if(i<13){box(.07,.12,2.75,wood,x,y+.4,z-1.35);box(.07,.12,2.75,wood,x,y+.87,z-1.35);}}
// Small, readable landing strip in the landscape.
const runway=new THREE.Mesh(new THREE.PlaneGeometry(16,90),mat('#838d50'));runway.rotation.x=-Math.PI/2;runway.position.set(0,terrainHeight(0,-55)+.04,-55);runway.receiveShadow=true;scene.add(runway);
const landingTarget=new THREE.Mesh(new THREE.RingGeometry(5.8,6.1,64),new THREE.MeshBasicMaterial({color:'#eee3af',side:THREE.DoubleSide}));landingTarget.rotation.x=-Math.PI/2;landingTarget.position.set(0,terrainHeight(0,-54)+.08,-54);scene.add(landingTarget);
// River follows terrain, with a lightly animated physical water surface.
const rv=[],rf=[];for(let i=0;i<161;i++){const z=-900+i*11,x=180+Math.sin(z*.004)*35;for(const dx of [-5,5])rv.push(x+dx,terrainHeight(x+dx,z)+.1,z);if(i){const a=(i-1)*2;rf.push(a,a+1,a+2,a+1,a+3,a+2);}}
const riverGeo=new THREE.BufferGeometry();riverGeo.setAttribute('position',new THREE.Float32BufferAttribute(rv,3));riverGeo.setIndex(rf);riverGeo.computeVertexNormals();scene.add(new THREE.Mesh(riverGeo,new THREE.MeshStandardMaterial({color:'#78948f',metalness:.32,roughness:.19,side:THREE.DoubleSide})));
const windsock=new THREE.Group();windsock.position.set(12,terrainHeight(12,-70),-70);scene.add(windsock);bar(new THREE.Vector3(0,0,0),new THREE.Vector3(0,5,0),.035,metal,windsock);
const sock=new THREE.Group();sock.position.y=4.9;windsock.add(sock);for(let i=0;i<6;i++){const o=new THREE.Mesh(new THREE.CylinderGeometry(.28-i*.032,.30-i*.032,.26,16,1,true),mat(i%2?'#f0e2bc':'#c95c39'));o.rotation.z=-Math.PI/2;o.position.x=.15+i*.255;sock.add(o);}

const pilot=new THREE.Group();scene.add(pilot);const pilotBody=new THREE.Group();pilot.add(pilotBody);
// Proportioned human GLB replaces the former boxes, with elbows and knees.
let pilotModel;
const seatFit={position:[0,.80650383234,-.21525777876],sourcePelvis:[0,.9393914938,.00706252456],rotationY:Math.PI,geometricAnchorMeasured:true,offlineTransformVerified:true,visualCollisionApproved:false,liveWebGL:false};
let motor,wingModel,treeTemplate,patchTemplate,propellerNodes=[];
const gltf=new GLTFLoader();let loaded=0;
function loadModel(file){return gltf.loadAsync(file.startsWith('/')?file:base+file).then(g=>{g.scene.traverse(o=>{if(o.isMesh){o.castShadow=true;o.receiveShadow=true;if(o.material){const ms=Array.isArray(o.material)?o.material:[o.material];for(const m of ms)if(/leaf|blade|petal|ripstop/i.test(m.name))m.side=THREE.DoubleSide;}}});$('loadcount').textContent=++loaded+' / 5 modeli';return g.scene;});}
const gates=[[-42,-190,36],[-140,-290,62],[-70,-430,88],[100,-390,75],[195,-220,52],[80,-105,35]];
const gateObjects=[];const gateMat=new THREE.MeshStandardMaterial({color:'#d7bb79',emissive:'#5c4521',emissiveIntensity:.3,metalness:.45,roughness:.32});
for(let i=0;i<gates.length;i++){const [x,z,y]=gates[i],g=new THREE.Mesh(new THREE.TorusGeometry(9,.09,6,64),gateMat.clone());g.position.set(x,terrainHeight(x,z)+y,z);const next=gates[(i+1)%gates.length];g.lookAt(next[0],g.position.y,next[1]);scene.add(g);gateObjects.push(g);}

const foliageBatches=[];let nextFoliageUpdate=0;
function instanceTemplate(template,positions,kind){
  template.updateMatrixWorld(true);
  template.traverse(o=>{if(!o.isMesh)return;const mesh=new THREE.InstancedMesh(o.geometry,o.material,positions.length);const matrix=new THREE.Matrix4(),local=o.matrixWorld.clone(),q=new THREE.Quaternion(),sc=new THREE.Vector3(),p=new THREE.Vector3();positions.forEach(([x,z,scale,rot=0],i)=>{p.set(x,terrainHeight(x,z),z);q.setFromAxisAngle(new THREE.Vector3(0,1,0),rot);sc.setScalar(scale);matrix.compose(p,q,sc).multiply(local);mesh.setMatrixAt(i,matrix);});mesh.castShadow=true;mesh.receiveShadow=true;mesh.computeBoundingSphere();scene.add(mesh);foliageBatches.push({mesh,positions,kind,matrices:positions.map((_,i)=>{const m=new THREE.Matrix4();mesh.getMatrixAt(i,m);return m;})});});
}
function updateFoliage(){
 if(state.time<nextFoliageUpdate)return;nextFoliageUpdate=state.time+.5;
 for(const b of foliageBatches){
  const selected=state.quality==='mobile'?b.positions.map(([x,z],i)=>({i,d:(x-state.x)**2+(z-state.z)**2})).sort((a,b)=>a.d-b.d).slice(0,b.kind==='tree'?8:36).map(o=>o.i):b.positions.map((_,i)=>i);
  b.mesh.count=selected.length;selected.forEach((source,i)=>b.mesh.setMatrixAt(i,b.matrices[source]));b.mesh.instanceMatrix.needsUpdate=true;b.mesh.computeBoundingSphere();
 }
}
async function ready(){
 try{
 [motor,wingModel,treeTemplate,patchTemplate,pilotModel]=await Promise.all([loadModel('paramotor-game.glb'),loadModel('paraglider-wing-game.glb'),loadModel('orchard-tree-game.glb'),loadModel('meadow-patch-game.glb'),loadModel(pilotAsset)]);
 // Preserve the authored seated bone transforms and inverse bind matrices.
 // Source forward +Z becomes the original scene's -Z; align the pelvis, not its bounding box.
 pilotModel.rotation.y=seatFit.rotationY;
 const pelvis=new THREE.Vector3(...seatFit.sourcePelvis).applyAxisAngle(new THREE.Vector3(0,1,0),seatFit.rotationY);
 pilotModel.position.copy(new THREE.Vector3(...seatFit.position).sub(pelvis));
 pilotBody.add(pilotModel);
 motor.position.set(0,.12,.31);motor.rotation.y=Math.PI;pilotBody.add(motor);motor.traverse(o=>{if(/propeller-spin/i.test(o.name))propellerNodes.push(o);});
 scene.add(wingModel);wingModel.visible=false;
 const trees=[[-8,10,.94,0],[-4,22,.8,1],[9,22,.9,2],[-29,7,1.15,.5],[-10,28,.85,0],[-28,-12,1,.6],[22,-38,1,1]];
 for(let i=0;i<(mobile?45:85);i++){const x=(rand()-.5)*1000,z=(rand()-.5)*1200;if(Math.abs(x)<40&&z>-150&&z<60)continue;if(Math.sin(x*.02+z*.01)>.2)trees.push([x,z,.7+rand()*.65,rand()*6.28]);}instanceTemplate(treeTemplate,trees,'tree');
 const patches=[];for(let i=0;i<(mobile?100:230);i++){const x=(rand()-.5)*80,z=30-rand()*150;if(Math.abs(x)<5&&z<-5)continue;patches.push([x,z,.65+rand()*.85,rand()*6.28]);}instanceTemplate(patchTemplate,patches,'grass');
 updateFoliage();state.ready=true;$('loading').hidden=true;$('next').disabled=false;updateUI();console.info('WORLDIFACT_WEB_SCENE_READY',JSON.stringify({version:'20261202-seated-pilot-preview',models:loaded,quality:state.quality,terrainVertices:pos.count,treeInstances:trees.length,meadowInstances:patches.length,renderer:renderer.getContext().getParameter(renderer.getContext().RENDERER)}));
 }catch(e){$('loading').innerHTML='<h2>Nie udało się wczytać modeli</h2><p>Odśwież stronę, aby wznowić pobieranie.</p><a href="/review/ogrod-o-swicie/">Otwórz poprzedni podgląd</a>'+fallbackProof;console.error('WORLDIFACT_ASSET_LOAD_FAILED',e);}
}

const chapters=[['Poranek w ogrodzie','Przygotuj napęd i uprząż. Na końcu ścieżki czeka otwarte pole.','Załóż napęd'],['Droga na pole','Spokojnie przejdź z ogrodu na miejsce startu.','Idź na pole'],['Sprawdzenie skrzydła','Podepnij uprząż i rozłóż linki. Sprawdź kierunek na rękawie wiatrowym.','Podepnij skrzydło'],['Przed startem','Silnik i skrzydło są gotowe.','Uruchom silnik'],['Pod wiatr','Postaw skrzydło i rozpocznij rozbieg.','Postaw skrzydło'],['Pierwszy lot','Skrzydło jest nad głową. Możesz wystartować.','Wystartuj'],['Nad polami','Leć przez złote kręgi albo zwiedzaj dolinę. Wróć do pola, kiedy zechcesz.',''],['Podejście do pola','Wracamy na łąkę. Obserwuj skrzydło i kierunek podejścia.',''],['Z powrotem w ogrodzie','Lot zapisany. Jutro czeka drugi przelot nad tym samym miejscem.','Dzień drugi'],['Dwa dni nad doliną','Możesz wrócić na kolejny lot.','Leć swobodnie']];
let phaseAge=0,walking=false,walkStart,landStart,camMode=3,audio,soundOn=false,elapsed=0;
function updateUI(){const c=state.phase===6?['Próba lotu z nowym pilotem','Pozycja siedząca. Dopasowanie uprzęży i chwytów wymaga kontroli 3D.','']:state.phase===7?['Podejście do pola','Powrót do pola według istniejącej mechaniki lotu.','']:['Próba zakończona','To podgląd integracji postaci; animacja chodu pozostaje do wykonania.','Powtórz próbę'];$('chapter').textContent='Dzień '+state.day+' · '+(state.day===1?'Pilot':'Drugi pilot');$('title').textContent=c[0];$('description').textContent=c[1];$('next').textContent=c[2];$('next').hidden=!c[2];$('next').disabled=walking||!state.ready;$('flight').hidden=state.phase!==6;$('stats').hidden=state.phase<6||state.phase>7;$('panel').classList.toggle('flying',state.phase===6||state.phase===7);$('progress').innerHTML=chapters.slice(0,9).map((_,i)=>'<i class="'+(i<=state.phase?'on':'')+'"></i>').join('');document.body.dataset.phase=state.phase;}
function phase(n){state.phase=n;phaseAge=0;updateUI();}
function save(){try{localStorage.setItem('worldifact-pilot-flight-test-v1',JSON.stringify({day:state.day,score:state.score,landings:state.landings,peak:state.peak,distance:state.distance}));}catch{}}
function reset(day=1){Object.assign(state,{phase:0,day,x:0,z:13,y:0,heading:Math.PI,speed:0,bank:0,flight:0,gate:0});walking=false;landStart=null;for(const k in keys)delete keys[k];for(const g of gateObjects)g.material.color.set('#d7bb79');phase(0);}
function next(){if(!state.ready||state.paused||state.phase===6||state.phase===7)return;reset(1);Object.assign(state,{x:0,z:-54,y:30,speed:17,throttle:.65});phase(6);}
function land(){if(state.paused||state.phase!==6||state.flight<3)return;landStart={x:state.x,z:state.z,y:state.y,t:0,duration:Math.max(13,Math.min(28,Math.hypot(state.x,state.z+54)/27)),heading:state.heading};phase(7);}
function initAudio(){if(audio)return;try{const ac=new(window.AudioContext||window.webkitAudioContext)(),gain=ac.createGain(),osc=ac.createOscillator(),filter=ac.createBiquadFilter();osc.type='sawtooth';filter.type='lowpass';filter.frequency.value=180;gain.gain.value=0;osc.connect(filter).connect(gain).connect(ac.destination);osc.start();audio={ac,gain,osc};}catch{}}
$('next').onclick=next;$('land').onclick=land;$('camera').onclick=()=>{camMode=(camMode+1)%4;$('camera').textContent=['Kamera: filmowa','Kamera: za plecami','Kamera: pilot','Kamera: postać'][camMode];};
$('pause').onclick=()=>{state.paused=!state.paused;$('pause').textContent=state.paused?'Wznów':'Pauza';};
$('sound').onclick=()=>{initAudio();soundOn=!soundOn;$('sound').textContent=soundOn?'Dźwięk: wł.':'Dźwięk: wył.';};
$('quality').onclick=()=>{state.quality=state.quality==='mobile'?'high':'mobile';nextFoliageUpdate=0;updateFoliage();renderer.setPixelRatio(Math.min(devicePixelRatio,state.quality==='mobile'?1:1.75));renderer.shadowMap.enabled=state.quality!=='mobile';$('quality').textContent=state.quality==='mobile'?'Grafika: oszczędna':'Grafika: wysoka';};
const keyMap={ArrowLeft:'left',a:'left',ArrowRight:'right',d:'right',ArrowUp:'up',w:'up',ArrowDown:'down',s:'down'};
addEventListener('keydown',e=>{if(keyMap[e.key]){keys[keyMap[e.key]]=true;e.preventDefault();}if(!e.repeat){if(e.code==='Space'){e.preventDefault();next();}if(e.key.toLowerCase()==='l')land();if(e.key.toLowerCase()==='c')$('camera').click();if(e.key==='Escape')$('pause').click();}});
addEventListener('keyup',e=>delete keys[keyMap[e.key]]);addEventListener('blur',()=>{for(const k in keys)delete keys[k];});
for(const btn of document.querySelectorAll('[data-hold]')){btn.onpointerdown=e=>{e.preventDefault();btn.setPointerCapture(e.pointerId);keys[btn.dataset.hold]=true;};for(const ev of ['pointerup','pointercancel','lostpointercapture'])btn.addEventListener(ev,()=>delete keys[btn.dataset.hold]);}
addEventListener('resize',()=>{camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();renderer.setSize(innerWidth,innerHeight);});
document.addEventListener('visibilitychange',()=>{if(document.hidden){state.paused=true;$('pause').textContent='Wznów';if(audio)audio.gain.gain.value=0;}});
function pollController(dt){
 let pads=[];try{pads=navigator.getGamepads?.()||[];}catch{controller.reset();}
 controllerInput=controller.sample(pads,!document.hidden&&document.hasFocus());
 const labels={standard:'Pad: standardowy · aktywny',disconnected:'Pad: naciśnij przycisk, aby wykryć',inactive:'Pad: okno nieaktywne','unsupported-mapping':'Pad: nieznany układ — użyj klawiatury'};
 $('padstatus').textContent=labels[controllerInput.status];
 for(const action of controllerInput.actions){
   if(action==='pause')$('pause').click();
   else if(action==='land')land();
   else if(action==='camera')$('camera').click();
   else if(action==='restart')next();
 }
 if(!state.paused){
   cameraYaw+=controllerInput.cameraX*dt*1.5;
   cameraPitch=clamp(cameraPitch+controllerInput.cameraY*dt*.8,-.35,1.1);
   state.throttle=updateThrottle(state.throttle,controllerInput.throttleDelta,dt);
 }
}
function input(){return mergeFlightInput(keys,controllerInput);}

function simulate(dt){
 phaseAge+=dt;state.time+=dt;
 if(walking){walkStart.t+=dt/7;const t=clamp(walkStart.t,0,1),s=t*t*(3-2*t);state.x=lerp(walkStart.x,0,s);state.z=lerp(walkStart.z,-26,s);state.heading=0;if(t===1){walking=false;phase(2);}}
 if(state.phase===6){const {turn,climb}=input();state.flight+=dt;state.speed=lerp(state.speed,11+state.throttle*10+climb*1.5,1-Math.exp(-dt*.8));state.bank=lerp(state.bank,-turn*.48,1-Math.exp(-dt*3));state.heading+=turn*dt*.55;state.y=clamp(state.y+(state.flight<5?4.6:climb*7+.25*Math.sin(state.time*.35))*dt,.3,230);state.x+=Math.sin(state.heading)*state.speed*dt;state.z-=Math.cos(state.heading)*state.speed*dt;state.distance+=state.speed*dt;state.peak=Math.max(state.peak,state.y);
 const gate=gates[state.gate];if(gate&&Math.hypot(state.x-gate[0],state.z-gate[1],state.y-gate[2])<12){state.score+=100;gateObjects[state.gate].material.color.set('#77bb8b');state.gate++;save();}
 if(Math.hypot(state.x,state.z)>900){state.heading+=Math.atan2(Math.sin(Math.atan2(-state.x,state.z)-state.heading),Math.cos(Math.atan2(-state.x,state.z)-state.heading))*dt*.5;}
 }
 if(state.phase===7&&landStart){landStart.t+=dt/landStart.duration;const t=clamp(landStart.t,0,1),s=t*t*(3-2*t),oldx=state.x,oldz=state.z;state.x=lerp(landStart.x,0,s);state.z=lerp(landStart.z,-54,s);state.y=landStart.y*(1-t*t);if(t<.97)state.heading=Math.atan2(state.x-oldx,-(state.z-oldz));state.bank=lerp(state.bank,0,dt*3);state.speed=lerp(17,0,t*t);if(t===1){state.y=0;state.landings++;state.score+=150;save();phase(state.day===1?8:9);$('description').textContent='Próba zakończona · '+state.score+' pkt. Pozycja siedząca jest zachowana; animacja wstawania nie została wykonana.';}}
}
function visuals(dt){
 updateFoliage();
 const y=terrainHeight(state.x,state.z)+state.y;pilot.position.set(state.x,y,state.z);pilot.rotation.y=-state.heading;pilotBody.rotation.z=state.bank;const flying=state.phase===6||state.phase===7;const gait=walking?Math.sin(state.time*11)*.6:0;
 // The GLB contains the reviewed static seated pose. No untested retargeting is applied.
 if(motor)motor.visible=state.phase>0;
 if(wingModel){wingModel.visible=state.phase>=2;const up=state.phase===5?clamp(phaseAge/2,0,1):flying?1:state.phase>=8?Math.max(0,1-phaseAge/3):0;wingModel.position.set(state.x,y+lerp(.5,wingFlightHeight,up),state.z+lerp(-8,0,up));wingModel.rotation.set(.02,-state.heading,state.bank*.75);wingModel.scale.set(1,lerp(.16,1,up),1);}
 sock.rotation.set(Math.sin(state.time*3)*.06,.5+Math.sin(state.time)*.09,.05);
 for(let i=0;i<gateObjects.length;i++){gateObjects[i].visible=flying;gateObjects[i].material.emissiveIntensity=i===state.gate?.7:.15;}
 dir.set(Math.sin(state.heading),0,-Math.cos(state.heading));target.set(state.x,y+(flying?3.5:1.05),state.z);desired.set(state.x,y,state.z);
 if(camMode===2&&flying){desired.addScaledVector(dir,.18);desired.y+=1.68;target.copy(desired).addScaledVector(dir,90);target.y-=6;}
 else if(flying){desired.addScaledVector(dir,-(mobile?18:15));desired.x+=camMode===0?8:0;desired.y+=camMode===0?9:6;target.addScaledVector(dir,5);}
 else if(camMode===3){desired.addScaledVector(dir,2.8);desired.x+=1.15;desired.y+=1.35;target.y=y+1.05;}
 else{desired.x+=mobile?4.3:4.7;desired.z+=state.phase<2?5:7;desired.y+=state.phase<2?2.4:4.4;if(state.phase>=2){target.z-=3;target.y+=1.1;}}
 if(flying&&camMode!==2){const orbit=desired.clone().sub(target);orbit.applyAxisAngle(new THREE.Vector3(0,1,0),cameraYaw);orbit.y+=Math.sin(cameraPitch)*12;desired.copy(target).add(orbit);}
 camera.position.lerp(desired,1-Math.exp(-dt*3));camera.lookAt(target);
 sun.target.position.copy(pilot.position);sun.position.copy(pilot.position).add(new THREE.Vector3(-80,85,-110));sky.position.copy(camera.position);
 $('height').textContent=Math.round(state.y)+' m';$('speed').textContent=Math.round(state.speed*3.6)+' km/h';$('time').textContent=Math.floor(state.flight/60).toString().padStart(2,'0')+':'+Math.floor(state.flight%60).toString().padStart(2,'0');$('mission').textContent='Trasa '+Math.min(state.gate,6)+' / 6 · '+state.score+' pkt';
 if(audio){audio.osc.frequency.value=35+state.speed*2;audio.gain.gain.setTargetAtTime(soundOn&&!state.paused&&state.phase>=4&&state.phase<8?.035:0,audio.ac.currentTime,.12);}
}
let last=performance.now(),frames=0;function frame(now){const dt=Math.min(.05,(now-last)/1000);last=now;pollController(dt);if(state.ready&&!state.paused)simulate(dt);visuals(dt);renderer.render(scene,camera);frames++;if(frames===180)console.info('WORLDIFACT_WEB_FRAME_OK',JSON.stringify({frames,drawCalls:renderer.info.render.calls,triangles:renderer.info.render.triangles,width:renderer.domElement.width,height:renderer.domElement.height,loadedModels:loaded}));requestAnimationFrame(frame);}camera.position.set(1.15,terrainHeight(0,13)+1.35,15.8);updateUI();ready();requestAnimationFrame(frame);
// Read-only diagnostics support reproducible checks, without hidden control paths.
window.worldifactDiagnostics=()=>({version:'20261202-seated-pilot-preview',state:{...state},frames,models:loaded,drawCalls:renderer.info.render.calls,triangles:renderer.info.render.triangles,foliage:foliageBatches.map(b=>({kind:b.kind,instances:b.mesh.count})),pixels:[renderer.domElement.width,renderer.domElement.height],pilot:{asset:'pilot-seated.glb',pose:'authored seated',seatFit,hasSkeleton:!!pilotModel?.getObjectByName('pelvis')},gamepad:{status:controllerInput.status,mapping:'standard-only',deadzone:.15},validation:{unreal:false,physicalController:false,liveWebGL:false}});
