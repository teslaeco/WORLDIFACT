import * as T from 'three';
import {GLTFLoader} from '../vendor/loaders/GLTFLoader.js';
import {CoastControls} from './controls.mjs';
import {createWorld,step,dive,pulse,interact,nearby,trainAt,roadY,railY,floor,sand,cap,SEA} from './simulation.mjs';
import {addDrone,buildRoutes,waterSurface} from './scenery.mjs';
const $=id=>document.getElementById(id);
const local=name=>new URL('./'+name,import.meta.url).href;
async function readScene(loader){
 const response=await fetch(local('coastal-site.glb.gz'));if(!response.ok)throw new Error('Coastal geometry HTTP '+response.status);
 // Use the gzip signature to support both opaque assets and proxies with automatic decompression.
 const data=new Uint8Array(await response.arrayBuffer());
 const buffer=data[0]===31 && data[1]===139 ? await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer() : data.buffer;
 return (await loader.parseAsync(buffer,local('./'))).scene;
}
async function loadTextures(renderer){
 const loader=new T.TextureLoader();const files={sand:'sand',sandNormal:'sand-normal',sandRough:'sand-rough',sky:'sky',asphalt:'asphalt',timber:'timber',stone:'limestone',tower:'lighthouse-render',steel:'steel',paint:'red-paint'};
 const output={};await Promise.all(Object.entries(files).map(async ([name,file])=>{
  const tex=await loader.loadAsync(local(file+'.jpg'));tex.colorSpace=['sandNormal','sandRough'].includes(name)?T.NoColorSpace:T.SRGBColorSpace;
  tex.anisotropy=Math.min(4,renderer.capabilities.getMaxAnisotropy());if(name!=='sky'){tex.wrapS=tex.wrapT=T.RepeatWrapping;}output[name]=tex;
 }));return output;
}
function bindMaterials(root,tex){
 root.traverse(obj=>{
  if(!obj.isMesh)return;const material=obj.material,name=material.name;obj.receiveShadow=true;obj.castShadow=!/Marram|marram|Dry golden/.test(name);
  if(name==='Dry golden coastal sand'){
   Object.assign(material,{map:tex.sand,normalMap:tex.sandNormal,roughnessMap:tex.sandRough});material.color.set(0xffffff);material.normalScale.set(.75,.75);
   const position=obj.geometry.attributes.position;for(let i=0;i<position.count;i++){const z=position.getZ(i);if(z< -32)position.setY(i,sand(position.getX(i),z));}position.needsUpdate=true;obj.geometry.computeVertexNormals();
  }else if(/Marram|marram/.test(name)){material.side=T.DoubleSide;material.color.multiplyScalar(1.35);
   // The new roadway and rail bed displace grass only inside their footprints.
   material.onBeforeCompile=shader=>{
    shader.vertexShader='varying float corridorZ;\n'+shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\n corridorZ=(modelMatrix*vec4(transformed,1.)).z;');
    shader.fragmentShader='varying float corridorZ;\n'+shader.fragmentShader.replace('#include <clipping_planes_fragment>','#include <clipping_planes_fragment>\n if(abs(corridorZ-19.)<3.58 || abs(corridorZ-27.)<2.4 || (corridorZ>22.45 && corridorZ<25.15)) discard;');
   };}
  else{
   const map=/timber/.test(name)?tex.timber:/limestone|Sandstone/.test(name)?tex.stone:/lighthouse render/.test(name)?tex.tower:/steel/.test(name)?tex.steel:/coated binocular shell/.test(name)?tex.paint:null;
   if(map){material.map=map;material.color.set(0xffffff);const g=obj.geometry,p=g.attributes.position,n=g.attributes.normal;const uv=new Float32Array(2*p.count);const tile=map===tex.tower?2:map===tex.steel?.33:1.2;
    // Pick projection from each geometric normal to retain grain on vertical and horizontal surfaces.
    for(let i=0;i<p.count;i++){const ax=Math.abs(n.getX(i)),ay=Math.abs(n.getY(i)),az=Math.abs(n.getZ(i));if(ay>=ax&&ay>=az){uv[i*2]=p.getX(i)/tile;uv[i*2+1]=p.getZ(i)/tile;}else{uv[i*2]=(ax>az?p.getZ(i):p.getX(i))/tile;uv[i*2+1]=p.getY(i)/tile;}}
    g.setAttribute('uv',new T.BufferAttribute(uv,2));}
  }
  material.needsUpdate=true;
 });
}
export async function launch(progress){
 const renderer=new T.WebGLRenderer({canvas:$('viewport'),antialias:true,powerPreference:'high-performance'});
 renderer.setPixelRatio(Math.min(devicePixelRatio||1,1.55));renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.18;
 const scene=new T.Scene(),cam=new T.PerspectiveCamera(68,1,.08,650),fog=new T.FogExp2(0xb4c5c9,.0055);scene.fog=fog;
 const loader=new GLTFLoader();const [coast,textures]=await Promise.all([readScene(loader),loadTextures(renderer)]);
 textures.sky.mapping=T.EquirectangularReflectionMapping;scene.background=textures.sky;scene.environment=textures.sky;scene.environmentIntensity=.64;
 const hemi=new T.HemisphereLight(0xe2eef6,0xb5a688,1.40);scene.add(hemi);
 const sun=new T.DirectionalLight(0xffe2b1,2.4);sun.position.set(-33,61,14);sun.castShadow=true;sun.shadow.mapSize.set(1024,1024);Object.assign(sun.shadow.camera,{left:-34,right:34,bottom:-32,top:32,near:3,far:150});sun.shadow.normalBias=.035;scene.add(sun);
 bindMaterials(coast,textures);scene.add(coast);buildRoutes(scene,textures);const waterTime=waterSurface(scene,textures.sky),drone=addDrone(scene);
 progress('Loading Estuary GT and the solar train…');
 const loadModel=async id=>(await loader.loadAsync(new URL('../models/'+id+'/'+id+'.glb',import.meta.url).href)).scene;
 const [car,train]=await Promise.all([loadModel('estuary-gt'),loadModel('solar-coast-train')]);for(const vehicle of [car,train]){scene.add(vehicle);vehicle.traverse(o=>{if(o.isMesh){o.castShadow=true;o.receiveShadow=true;}});}
 const wheels=[];car.traverse(item=>{if(/^Wheel_(FL|FR|RL|RR)$/.test(item.name))wheels.push(item);});
 const state=createWorld(),target=new T.Vector3(),smoothed=new T.Vector3(),eye=new T.Vector3();const ready={car:true,train:true};let paused=false,cold=true,lastMode=null;
 const actions={use:()=>interact(state,ready),dive:()=>dive(state),pulse:()=>pulse(state),pause:()=>setPause(!paused),cancel:()=>setPause(true)};
 const controls=new CoastControls(actions);
 function setPause(on){paused=on;controls.enabled=!on;$('paused').hidden=!on;$('hud').hidden=on;controls.reset();cold=true;}
 $('resume').addEventListener('click',()=>setPause(false));
 const crew=state.mechanic;
 let mechanicHead=null,headBase=null,mechanicModel=null;
 $('mechanic').addEventListener('click',async()=>{
  if(crew.loaded)return;
  const button=$('mechanic'),message=$('crew-status');
  button.disabled=true;message.textContent='Loading the full-resolution character…';
  try {
   const person=await loadModel('harbour-mechanic');
   const bounds=new T.Box3().setFromObject(person);
   const scale=1.76/(bounds.max.y-bounds.min.y),centre=bounds.getCenter(new T.Vector3());
   person.scale.multiplyScalar(scale);
   person.position.set(-centre.x*scale,-bounds.min.y*scale,-centre.z*scale);
   mechanicModel=new T.Group();mechanicModel.add(person);mechanicModel.rotation.y=.72;
   mechanicModel.position.set(crew.x,floor(crew.x,crew.z),crew.z);
   person.traverse(item=>{if(item.isMesh){item.castShadow=true;item.receiveShadow=true;}});
   mechanicHead=person.getObjectByName('head');if(mechanicHead)headBase=mechanicHead.quaternion.clone();
   scene.add(mechanicModel);crew.loaded=true;button.hidden=true;
   message.textContent='The harbour mechanic is beside the viewing deck.';
  } catch(error) {
   message.textContent='Character download failed. Tap again to retry.';button.disabled=false;
  }
 });
 const gaze=new T.Quaternion(),turnRotation=new T.Quaternion(),yawAxis=new T.Vector3(0,1,0);
 const shotGeometry=new T.SphereGeometry(.14,12,8),ally=new T.MeshBasicMaterial({color:0x7efff4}),enemy=new T.MeshBasicMaterial({color:0xff7949}),shotMeshes=new Map();
 const skyColor=new T.Color(0x245d62);let below=false;
 const resize=()=>{const w=renderer.domElement.clientWidth,h=renderer.domElement.clientHeight;renderer.setSize(w,h,false);cam.aspect=w/h;cam.updateProjectionMatrix();};new ResizeObserver(resize).observe(renderer.domElement);resize();
 const labels={walk:'On foot',swim:'Swimming',drive:'Estuary GT',train:'Solar Coast train'};
 const interaction={mechanic:'Talk to mechanic',exit:'Step out',train:'Board train',car:'Enter car',drone:'Drone trial'};let lastHud='',hudAt=0,previous=performance.now();
 function draw(now){
  const dt=Math.max(0,Math.min((now-previous)/1000,1));previous=now;const i=controls.sample();if(paused)return;
  state.yaw+=controls.pointer.x;state.pitch=cap(state.pitch+controls.pointer.y,-1.3,1.15);controls.pointer={x:0,y:0};
  // Keep train schedules and input travel independent of rendering speed. Each
  // physical substep remains small enough to resolve the steps, rails and pulses.
  for(let remaining=dt;remaining>0;){
   const seconds=Math.min(remaining,1/30);
   step(state,i,seconds);remaining-=seconds;
  }
  waterTime.value=state.time;
  if(state.mode!==lastMode){cold=true;lastMode=state.mode;}
  const trainState=trainAt(state.time);train.position.set(trainState.x,railY(trainState.x)+.17,trainState.z);train.rotation.y=-trainState.yaw;
  car.position.set(state.car.x,roadY(state.car.x)+.018,state.car.z);car.rotation.y=-state.car.yaw;
  for(const wheel of wheels)wheel.rotation.x-=state.car.speed*dt/.342;
  if(state.mode==='drive'){
   const fx=Math.sin(state.car.yaw),fz=-Math.cos(state.car.yaw);eye.set(state.x-fx*5.65,state.y+2.2,state.z-fz*5.65);target.set(state.x+fx*3,state.y+.2,state.z+fz*3);
   if(cold)smoothed.copy(eye);smoothed.lerp(eye,1-Math.exp(-dt*7));cam.position.copy(smoothed);cam.lookAt(target);
  }else if(state.mode==='train'){
   eye.set(state.x+Math.sin(state.yaw)*6,state.y+2.65,state.z-Math.cos(state.yaw)*6);cam.position.copy(eye);cam.lookAt(state.x,state.y-.8,state.z);
  }else{cam.position.set(state.x,state.y,state.z);cam.rotation.order='YXZ';cam.rotation.set(state.pitch,-state.yaw,0);}
  cold=false;const underwater=state.mode==='swim' && state.y<SEA-.07;if(underwater!==below){below=underwater;scene.background=below?skyColor:textures.sky;fog.color.set(below?0x245d62:0xb4c5c9);fog.density=below?.135:.0055;}
  if(mechanicHead){
   const close=Math.hypot(state.x-crew.x,state.z-crew.z)<5;
   const turn=close?cap(Math.atan2(state.x-crew.x,state.z-crew.z)-mechanicModel.rotation.y,-.48,.48):0;
   gaze.copy(headBase).premultiply(turnRotation.setFromAxisAngle(yawAxis,turn));
   mechanicHead.quaternion.slerp(gaze,1-Math.exp(-dt*3.5));
  }
  drone.group.position.set(state.drone.x,state.drone.y,state.drone.z);drone.group.rotation.y=state.time*.42;for(const r of drone.rotors)r.rotation.y+=dt*(state.drone.active?38:20);
  for(const [shot,mesh] of shotMeshes)if(!state.shots.includes(shot)){scene.remove(mesh);shotMeshes.delete(shot);}
  for(const shot of state.shots){if(!shotMeshes.has(shot)){const mesh=new T.Mesh(shotGeometry,shot.enemy?enemy:ally);scene.add(mesh);shotMeshes.set(shot,mesh);}shotMeshes.get(shot).position.set(shot.x,shot.y,shot.z);}
  if(now>=hudAt){hudAt=now+160;const action=nearby(state),mode=below?'Diving':labels[state.mode];const label=state.drone.active&&action==='drone'?'End trial':(interaction[action]||'Interact');$('use').textContent=label;$('use').disabled=!action;$('dive').disabled=state.mode!=='swim';$('dive').textContent=state.diving?'Surface':'Dive';$('pulse').disabled=!state.drone.active;
   $('state').textContent=mode;$('info').textContent=state.mode==='drive'?`${Math.round(Math.abs(state.car.speed)*3.6)} km/h · Coast Road`:state.mode==='train'?(trainState.stopped?'Station · doors open':'Riding the estuary line'):state.mode==='swim'?`Depth ${Math.max(0,SEA-state.y).toFixed(1)} m`:(i.pad?'Gamepad connected':'Lighthouse headland');
   const message=state.noticeTime>0?state.notice:state.drone.active?`Shields ${state.shield} / 3 · Drone ${state.drone.energy} / 3`:action?`${label} · E / A`:'';
   if(message!==lastHud){$('hint').textContent=message;lastHud=message;}}
  renderer.render(scene,cam);
 }
 renderer.setAnimationLoop(draw);
}
