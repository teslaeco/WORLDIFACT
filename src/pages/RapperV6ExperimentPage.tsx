import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { RAPPER_V6, ROLE_BY_MATERIAL, readStoredTextureArchive, type TextureEntry } from '../lib/rapperV6Experiment'
import './RapperV6ExperimentPage.css'

type ModelView={root:THREE.Object3D;materials:Map<string,THREE.MeshStandardMaterial[]>}
type ViewState={scene:THREE.Scene;renderer:THREE.WebGLRenderer;camera:THREE.PerspectiveCamera;controls:OrbitControls;loaded:ModelView|null;textures:THREE.Texture[]}
const MB=(size:number)=>(size/1_000_000).toFixed(1)+' MB'

export default function RapperV6ExperimentPage(){
 const host=useRef<HTMLDivElement>(null)
 const view=useRef<ViewState|null>(null)
 const rotate=useRef(true)
 const [autoRotate,setAutoRotate]=useState(true)
 const [model,setModel]=useState<File|null>(null)
 const [packs,setPacks]=useState<File[]>([])
 const [status,setStatus]=useState('Select a real GLB model to open the 3D preview.')
 const [error,setError]=useState('')
 const [groups,setGroups]=useState(0)
 const [loadedStats,setLoadedStats]=useState<{meshes:number;triangles:number;roles:number;sha256:string|null}|null>(null)
 const [modelRevision,setModelRevision]=useState(0)
 const [busy,setBusy]=useState(false)
 useEffect(()=>{rotate.current=autoRotate},[autoRotate])
 useEffect(()=>{
  const el=host.current
  if(!el)return
  const scene=new THREE.Scene();scene.background=new THREE.Color('#13201b')
  const camera=new THREE.PerspectiveCamera(43,1,.01,300)
  camera.up.set(0,0,1);camera.position.set(5,-8,5)
  const renderer=new THREE.WebGLRenderer({antialias:true,powerPreference:'high-performance'})
  renderer.outputColorSpace=THREE.SRGBColorSpace
  renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,1.7))
  renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=1.4
  el.appendChild(renderer.domElement)
  scene.add(new THREE.HemisphereLight(0xf2f7ff,0x333d37,2.3))
  for(const [x,y,z,intensity] of [[3,-7,9,3],[-5,2,5,1.6],[0,7,6,1.1]]){
   const light=new THREE.DirectionalLight(0xffffff,intensity)
   light.position.set(x,y,z);scene.add(light)
  }
  const grid=new THREE.GridHelper(9,20,0x477361,0x253c31)
  grid.rotation.x=Math.PI/2;grid.position.z=-.06;scene.add(grid)
  const control=new OrbitControls(camera,renderer.domElement)
  control.enableDamping=true;control.target.set(0,0,2.1);control.autoRotateSpeed=.7
  const resize=()=>{
   const w=Math.max(210,el.clientWidth),h=Math.max(300,el.clientHeight)
   renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix()
  }
  resize()
  const observer=new ResizeObserver(resize);observer.observe(el)
  const state:ViewState={scene,renderer,camera,controls:control,loaded:null,textures:[]};view.current=state
  let id=0;const paint=()=>{
   control.autoRotate=rotate.current;control.update();renderer.render(scene,camera)
   id=requestAnimationFrame(paint)
  };paint()
  return ()=>{
   cancelAnimationFrame(id);observer.disconnect();control.dispose()
   if(state.loaded)scene.remove(state.loaded.root)
   for(const t of state.textures)t.dispose()
   renderer.dispose();el.removeChild(renderer.domElement);view.current=null
  }
 },[])

 useEffect(()=>{
  const current=view.current
  if(!current||!model)return
  let cancelled=false
  setError('');setBusy(true);setGroups(0);setLoadedStats(null)
  setStatus('Loading '+model.name+' ('+MB(model.size)+')…')
  void (async()=>{
   if(model.size>100*1024*1024)throw Error('Choose a GLB smaller than 100 MB')
   const bytes=await model.arrayBuffer()
   if(String.fromCharCode(...new Uint8Array(bytes.slice(0,4)))!=='glTF')throw Error('File is not a GLB')
   const asset=await new GLTFLoader().parseAsync(bytes,'')
   if(cancelled)return
   if(current.loaded)current.scene.remove(current.loaded.root)
   for(const texture of current.textures)texture.dispose()
   current.textures=[]
   const materials=new Map<string,THREE.MeshStandardMaterial[]>()
   let count=0,triangles=0
   asset.scene.traverse(node=>{
    if(!(node instanceof THREE.Mesh))return
    count++
    const geometry=node.geometry
    if(geometry){
     const indexCount=geometry.index?.count ?? geometry.attributes.position?.count ?? 0
     triangles+=Math.floor(indexCount/3)
    }
    const list=Array.isArray(node.material)?node.material:[node.material]
    for(const material of list){
     if(!(material instanceof THREE.MeshStandardMaterial))continue
     const role=ROLE_BY_MATERIAL[material.name]||material.name
     const previous=materials.get(role)||[]
     materials.set(role,[...previous,material])
    }
   })
   const bounds=new THREE.Box3().setFromObject(asset.scene)
   if(!bounds.isEmpty()){
    const center=bounds.getCenter(new THREE.Vector3())
    const sphere=bounds.getBoundingSphere(new THREE.Sphere())
    const distance=Math.max(3,sphere.radius*2.8)
    current.controls.target.copy(center)
    current.camera.position.set(center.x+distance*.35,center.y-distance,center.z+distance*.3)
    current.camera.near=Math.max(.005,distance/500);current.camera.far=distance*30
    current.camera.updateProjectionMatrix();current.controls.update()
   }
   const hash=globalThis.crypto?.subtle
    ?Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('')
    :null
   current.loaded={root:asset.scene,materials}
   current.scene.add(asset.scene)
   setLoadedStats({meshes:count,triangles,roles:materials.size,sha256:hash})
   setModelRevision(revision=>revision+1)
   setStatus('Loaded '+count+' real 3D meshes / '+triangles.toLocaleString('en-US')+' triangles. Select separate PBR ZIPs to add materials.')
  })().catch(e=>{if(!cancelled){setError(e instanceof Error?e.message:'Loading failed');setStatus('Load failed')}})
   .finally(()=>{if(!cancelled)setBusy(false)})
  return ()=>{cancelled=true}
 },[model])
 useEffect(()=>{
  const current=view.current
  if(!current?.loaded||!packs.length)return
  let cancelled=false
  setBusy(true);setError('')
  const unpackTexture=async(entry:TextureEntry)=>{
   const url=URL.createObjectURL(new Blob([new Uint8Array(entry.bytes)],{type:'image/jpeg'}))
   try{return await new THREE.TextureLoader().loadAsync(url)}
   finally{URL.revokeObjectURL(url)}
  }
  void (async()=>{
   const roles=new Set<string>()
   for(const pack of packs){
    if(cancelled)return
    setStatus('Reading '+pack.name)
    const entries=readStoredTextureArchive(await pack.arrayBuffer())
    const role=entries[0].role
    if(roles.has(role))throw Error('Duplicate category: '+role)
    roles.add(role)
    const textures={} as Record<string,THREE.Texture>
    for(const entry of entries){
     const texture=await unpackTexture(entry)
     if(cancelled){texture.dispose();return}
     texture.flipY=false;texture.wrapS=THREE.RepeatWrapping;texture.wrapT=THREE.RepeatWrapping
     if(entry.kind==='baseColor')texture.colorSpace=THREE.SRGBColorSpace
     texture.needsUpdate=true;textures[entry.kind]=texture;current.textures.push(texture)
    }
    for(const m of current.loaded?.materials.get(role)||[]){
     m.color.set(0xffffff);m.map=textures.baseColor;m.normalMap=textures.normal
     m.normalScale.set(.75,.75);m.metalnessMap=textures.metallicRoughness
     m.roughnessMap=textures.metallicRoughness;m.metalness=1;m.roughness=1;m.needsUpdate=true
    }
    setGroups(roles.size);setStatus(roles.size+' separate PBR material set(s) applied.')
   }
  })().catch(e=>{if(!cancelled)setError(e instanceof Error?e.message:'Texture failure')})
   .finally(()=>{if(!cancelled)setBusy(false)})
  return ()=>{cancelled=true}
 },[packs,model,modelRevision])

 return <main className="rapper-v6-page">
  <header className="rapper-v6-head"><Link to="/world">WORLDIFACT <span>/ EXPERIMENTS</span></Link><Link to="/account/models">My models</Link></header>
  <section className="rapper-v6-intro">
   <span className="rapper-v6-eyebrow">3D CHARACTER LAB · V6 · EXPERIMENTAL</span>
   <h1>Sandstone Rapper.</h1>
   <p>Real separate geometry and PBR textures. Inspect the experimental 3D character from every direction.</p>
   <p className="rapper-v6-warning">Local procedural reconstruction; not an accepted H100 result. The experimental assets are not yet publicly hosted. Your selected GLB and material ZIPs remain local in this browser session.</p>
  </section>
  <div className="rapper-v6-layout">
   <section className="rapper-v6-stage" aria-label="Interactive 3D preview">
    <div className="rapper-v6-canvas" ref={host}/>
    {!model&&<div className="rapper-v6-empty">Choose the V6 geometry GLB or embedded 2K preview to see the actual model. No paid generation happens on this page.</div>}
    <div className="rapper-v6-controls"><label><input type="checkbox" checked={autoRotate} onChange={e=>setAutoRotate(e.target.checked)}/> Rotate automatically</label><span>Drag · Rotate · Zoom</span></div>
   </section>
   <aside className="rapper-v6-details"><h2>Experiment V6</h2>
    <dl><div><dt>Separate meshes</dt><dd>{loadedStats?.meshes??RAPPER_V6.meshCount}</dd></div>
     <div><dt>Triangles</dt><dd>{(loadedStats?.triangles??RAPPER_V6.triangles).toLocaleString('en-US')}</dd></div>
     <div><dt>PBR material groups</dt><dd>{RAPPER_V6.textureSets}</dd></div>
     <div><dt>Separate texture maps</dt><dd>{RAPPER_V6.textureMaps}</dd></div>
     <div><dt>Full-resolution materials</dt><dd>8K head &amp; hoodie</dd></div>
     <div><dt>Embedded mobile preview</dt><dd>2K</dd></div></dl>
    <label className="rapper-v6-upload">1 · Load model GLB<input type="file" accept=".glb" onChange={e=>setModel(e.currentTarget.files?.[0]||null)}/></label>
    <label className="rapper-v6-upload">2 · Add material ZIPs<input type="file" accept=".zip" multiple onChange={e=>setPacks(Array.from(e.currentTarget.files||[]))}/></label>
    <p role="status" className="rapper-v6-status">{busy?'Working · ':''}{status}</p>
    {error&&<p role="alert" className="rapper-v6-error">{error}</p>}
    {groups>0&&<p>{groups} / 10 texture groups active</p>}
    <h3>{loadedStats?'Selected model SHA-256':'Reference geometry SHA-256'}</h3><code>{loadedStats?.sha256??(loadedStats?'SHA-256 unavailable in this browser':RAPPER_V6.geometrySha256)}</code>
    <p className="rapper-v6-small">Use the embedded 2K GLB on phones. The ten full PBR texture archives need significantly more GPU memory. Unverified hosted downloads are deliberately hidden.</p>
   </aside>
  </div>
 </main>
}