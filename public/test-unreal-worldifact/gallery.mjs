let THREE, GLTFLoader, OrbitControls;
try {
  THREE = await import('three');
  ({GLTFLoader} = await import('three/addons/loaders/GLTFLoader.js'));
  ({OrbitControls} = await import('three/addons/controls/OrbitControls.js'));
} catch (error) {
  console.warn('3D dependencies unavailable; retaining rendered views and downloads.', error);
}

const $ = id => document.getElementById(id);
const canvas = $('viewer');
const scene = THREE ? new THREE.Scene() : null;
const camera = THREE ? new THREE.PerspectiveCamera(38, 1, .01, 1000) : null;
let renderer, controls;
try {
  if(!THREE || !GLTFLoader || !OrbitControls) throw Error('3D dependencies unavailable');
  renderer = new THREE.WebGLRenderer({canvas, antialias:true, alpha:true});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.4;
  controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true; controls.dampingFactor = .08;
} catch (error) {
  renderer?.dispose(); renderer = undefined; controls = undefined;
  console.warn('WebGL unavailable; retaining rendered views and downloads.', error);
  canvas.hidden = true;
  $('orbit').disabled = true;
  $('orbit').textContent = '3D unavailable';
}
if(scene) scene.add(new THREE.HemisphereLight(0xf6f5e9, 0x526557, 3));
if(scene) for (const [position, intensity] of [[[3,4,5],4],[[-3,1,-2],2],[[0,-4,2],1]]) {
  const light = new THREE.DirectionalLight(0xffffff, intensity); light.position.set(...position); scene.add(light);
}
let model, modelAssetId, activeAsset, activeViewIndex = 0, selection = 0, assets = [], disposed = false;
let stopAgentTools = () => {};
const loadingManager = THREE ? new THREE.LoadingManager() : null;
const loader = GLTFLoader ? new GLTFLoader(loadingManager) : null;
const safePath = path => {
  if (typeof path !== 'string' || path.includes('..') || !/^[a-zA-Z0-9_./-]+$/.test(path) || path.startsWith('/')) throw Error('Invalid asset path');
  return new URL(path, import.meta.url).href;
};
function imagePath(view) {
  const url = new URL(safePath(view.path));
  const digest=view.image_sha256 || view.source_png_sha256;
  if(/^[a-f0-9]{64}$/.test(digest || '')) url.searchParams.set('v',digest);
  return url.href;
}
function dispose(root) {
  const textures = new Set(), materials = new Set(), geometry = new Set();
  root.traverse(object => {
    if(object.geometry) geometry.add(object.geometry);
    for (const material of [].concat(object.material || [])) {
      materials.add(material);
      for (const value of Object.values(material)) if(value?.isTexture) textures.add(value);
    }
  });
  for (const value of [...textures,...materials,...geometry]) value.dispose();
}
function resize() {
  if(!renderer)return;
  const box = canvas.parentElement.getBoundingClientRect();
  renderer.setSize(box.width, box.height, false); camera.aspect = box.width / box.height; camera.updateProjectionMatrix();
}
const observer = new ResizeObserver(resize); observer.observe(canvas.parentElement);
const fileSize = value => Number.isSafeInteger(value) && value > 0 ? (value / 1000000).toFixed(1) + ' MB' : 'size unavailable';
function showView(index) {
  const view = activeAsset?.views[index];
  if(!view)return;
  ++selection; loadingManager?.abort(); activeViewIndex = index;
  document.querySelectorAll('#views button').forEach((button,i)=>button.setAttribute('aria-pressed',String(i===index)));
  $('still').src=imagePath(view);$('still').alt=activeAsset.name+' — '+view.label;$('still').hidden=false;
  $('view-label').textContent=view.label+' · Blender render';$('status').textContent='';
  $('orbit').hidden=!activeAsset.glb;
  $('orbit').disabled=!renderer || !activeAsset.glb;$('orbit').textContent=renderer ? (modelAssetId===activeAsset.id ? 'Show loaded 3D' : 'Load 3D · '+fileSize(activeAsset.glb_bytes)) : '3D unavailable';
  document.querySelector('.viewer-help').textContent=activeAsset.glb ? 'Choose a view below · Full geometry loads only on request' : 'Choose one of ten rendered views';
}
function show3D() {
  if(!renderer)return;
  $('still').hidden=true;$('view-label').textContent='Interactive geometry';
  document.querySelectorAll('#views button').forEach(button=>button.setAttribute('aria-pressed','false'));
  document.querySelector('.viewer-help').textContent='Drag to orbit · Scroll or pinch to zoom';
}
async function load3D() {
  if(!renderer || !activeAsset?.glb)return;
  if(modelAssetId===activeAsset.id) {show3D();return;}
  const ticket=++selection, asset=activeAsset;loadingManager?.abort();
  $('status').textContent='Loading full geometry · '+fileSize(asset.glb_bytes)+'…';$('orbit').disabled=true;
  try {
    const result=await loader.loadAsync(safePath(asset.glb));
    if(ticket!==selection || disposed) {dispose(result.scene);return;}
    if(model){scene.remove(model);dispose(model);} model=result.scene;modelAssetId=asset.id;scene.add(model);
    const box=new THREE.Box3().setFromObject(model),center=box.getCenter(new THREE.Vector3()),size=box.getSize(new THREE.Vector3());
    const radius=Math.max(size.length()/2,.01);controls.target.copy(center);
    camera.position.copy(center).add(new THREE.Vector3(1,.75,1.25).normalize().multiplyScalar(radius*3.5));
    camera.near=radius/100;camera.far=radius*100;camera.updateProjectionMatrix();controls.minDistance=radius*.2;controls.maxDistance=radius*12;controls.update();
    $('status').textContent='';$('orbit').disabled=false;$('orbit').textContent='Show loaded 3D';show3D();
  } catch(error) {
    if(ticket!==selection || disposed)return;
    $('status').textContent='The 3D file could not load. The rendered views and downloads remain available.';$('orbit').disabled=false;console.error(error);
  }
}
$('orbit').addEventListener('click',load3D);
function select(index) {
  const asset=assets[index];if(!asset)throw Error('Unknown asset');
  ++selection;loadingManager?.abort();activeAsset=asset;
  if(model && modelAssetId!==asset.id){scene.remove(model);dispose(model);model=undefined;modelAssetId=undefined;}
  $('asset-title').textContent=asset.name;$('asset-description').textContent=asset.description;
  $('metrics').replaceChildren();
  for(const [label,value] of [['Triangles',Number(asset.triangles).toLocaleString('en-US')],['Mesh objects',asset.mesh_objects],['Renders',asset.views.length],['Full GLB',fileSize(asset.glb_bytes)],['Engine status',asset.unreal_verified ? 'Imported in UE '+asset.engine_review.engine_version : 'Import pending']]) {
    if(label==='Full GLB' && !asset.glb)continue;
    const row=document.createElement('div'),term=document.createElement('dt'),definition=document.createElement('dd');
    term.textContent=label;definition.textContent=value;row.append(term,definition);$('metrics').append(row);
  }
  $('downloads').replaceChildren();
  for(const [label,path,bytes] of [['Download GLB',asset.glb,asset.glb_bytes],['Download Blender master',asset.blend,asset.blend_bytes]]) {
    if(!path)continue;const link=document.createElement('a');link.href=safePath(path);link.textContent=label+' · '+fileSize(bytes)+' ↗';link.download='';$('downloads').append(link);
  }
  if(asset.unreal_verified && asset.engine_review?.report) {
    const link=document.createElement('a');link.href=safePath(asset.engine_review.report);link.textContent='Engine import receipt ↗';$('downloads').append(link);
    if(asset.engine_review.image){const image=document.createElement('a');image.href=safePath(asset.engine_review.image);image.textContent='View the Unreal render ↗';$('downloads').append(image);}
  }
  $('asset-evidence').textContent=asset.material_status || 'Material fidelity and final texture baking remain under review.';
  document.querySelectorAll('#asset-tabs button').forEach((button,i)=>button.setAttribute('aria-pressed',String(i===index)));
  $('views').replaceChildren();
  asset.views.forEach((view,i)=>{
    const button=document.createElement('button'),image=document.createElement('img'),label=document.createElement('span');
    button.type='button';button.setAttribute('aria-pressed','false');image.src=imagePath(view);image.alt=asset.name+' — '+view.label;image.loading='lazy';label.textContent=view.label;
    button.append(image,label);button.addEventListener('click',()=>showView(i));$('views').append(button);
  });
  const detail=asset.details?.[0], detailPanel=$('asset-detail');
  if(detailPanel){
    detailPanel.hidden=!detail;
    if(detail){$('detail-image').src=imagePath(detail);$('detail-image').alt=asset.name+' — '+detail.label;$('detail-link').href=imagePath(detail);$('detail-caption').textContent=detail.label+' · Additional detail render, separate from the ten inspection views.';}
  }
  showView(0);
}
function showSceneStudies(catalog) {
  const studies=Array.isArray(catalog.scenes)?catalog.scenes:(catalog.scene?[catalog.scene]:[]);
  const first=$('scene-study');
  studies.forEach((study,index)=>{
    const section=index===0?first:document.createElement('section');section.className='scene-study';section.hidden=false;
    if(index)first.parentNode.insertBefore(section,first.parentNode.querySelector('.next'));
    section.replaceChildren();const copy=document.createElement('div'),eyebrow=document.createElement('p'),heading=document.createElement('h2'),description=document.createElement('p'),downloads=document.createElement('div');
    eyebrow.className='eyebrow';eyebrow.textContent='SCENE STUDY';heading.textContent=study.name;
    description.textContent=study.description||'An authored Blender environment study. Unreal import and gameplay remain pending.';
    downloads.className='downloads';if(!index)downloads.id='scene-downloads';
    for(const [label,path,bytes] of [['Download scene GLB',study.glb,study.glb_bytes],['Download scene master',study.blend,study.blend_bytes]]){
      if(!path)continue;const link=document.createElement('a');link.href=safePath(path);link.textContent=label+(bytes?' · '+fileSize(bytes):'')+' ↗';link.download='';downloads.append(link);
    }
    for(const view of study.views||[]){const link=document.createElement('a');link.href=imagePath(view);link.textContent=view.label+' ↗';downloads.append(link);}
    copy.append(eyebrow,heading,description,downloads);
    if(study.credits){const credit=document.createElement('p');credit.className='small';credit.textContent=study.credits;copy.append(credit);}
    const hero=document.createElement('img');hero.id=index?'scene-hero-'+index:'scene-hero';hero.src=imagePath({path:study.image,source_png_sha256:study.source_png_sha256});hero.alt=study.image_alt||study.name+' — Blender scene render';hero.loading='lazy';
    if(study.play){const go=document.createElement('a');go.href=safePath(study.play);go.textContent=study.play_label||'Play the synthesizer ↗';downloads.append(go);}
    if(study.motion){const film=document.createElement('video');film.setAttribute('controls','');film.setAttribute('playsinline','');film.preload='none';film.poster=hero.src;film.src=safePath(study.motion);film.setAttribute('aria-label',study.name);section.append(copy,film);}
    else section.append(copy,hero);
  });
}
renderer?.setAnimationLoop(()=>{if(!document.hidden && $('still').hidden){controls.update();renderer.render(scene,camera);}});
try {
  const response=await fetch(new URL('./catalog.json',import.meta.url));if(!response.ok)throw Error('catalog unavailable');
  const catalog=await response.json();assets=catalog.assets;
  if(!Array.isArray(assets)||!assets.length)throw Error('No assets published yet');
  assets.forEach((asset,i)=>{const button=document.createElement('button');button.type='button';button.textContent=asset.name;button.addEventListener('click',()=>select(i));$('asset-tabs').append(button);});
  $('receipt-note').textContent=catalog.receipt_note || 'Model evidence is separate from Unreal validation.';
  showSceneStudies(catalog);
  select(0);
  try {
    const {registerGalleryTools}=await import('./webmcp.mjs');
    const registration=await registerGalleryTools({catalog,
      getSelected:()=>({assetId:activeAsset.id,viewIndex:activeViewIndex,mode:$('still').hidden?'interactive':'rendered'}),
      selectView:(assetId,viewIndex)=>{select(assets.findIndex(asset=>asset.id===assetId));showView(viewIndex);}
    });
    stopAgentTools=registration.dispose;if(disposed)stopAgentTools();
    $('agent-status').textContent=registration.available ? 'Browser agent tools ready · 3 local tools' : 'Browser agent tools unavailable in this browser';
    $('agent-status').dataset.available=String(registration.available);
    $('agent-status').dataset.reason=registration.reason || '';
  } catch(error) {$('agent-status').textContent='Browser agent tools unavailable';console.warn(error);}

} catch(error){$('status').textContent='The asset catalog is not available yet. No completed engine test is claimed.';console.error(error);}
window.addEventListener('pagehide',()=>{disposed=true;selection++;loadingManager?.abort();stopAgentTools();renderer?.setAnimationLoop(null);observer.disconnect();controls?.dispose();if(model)dispose(model);renderer?.dispose();},{once:true});
