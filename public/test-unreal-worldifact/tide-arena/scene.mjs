import * as T from 'three';
import {GLTFLoader} from '../vendor/loaders/GLTFLoader.js';
import {match,tick,rival} from './duel.mjs';
import {character} from './pose.mjs';
import {controls} from './input.mjs';
import {shoreline} from './shore.mjs';

const $=s=>document.querySelector(s);
const modelIds=['coastal-sound-engineer','harbour-mechanic'];
const colours=[0x66ead9,0xffae74];
export async function play(report) {
  const renderer=new T.WebGLRenderer({canvas:$('#view'),antialias:true,alpha:false,powerPreference:'high-performance'});
  try {
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,1.6));renderer.outputColorSpace=T.SRGBColorSpace;
    renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.12;
    const scene=new T.Scene(),camera=new T.PerspectiveCamera(34,1,.1,350);
    const loader=new GLTFLoader(),texture=new T.TextureLoader();
    const sky=await texture.loadAsync('../coast-game/sky.jpg');sky.colorSpace=T.SRGBColorSpace;sky.mapping=T.EquirectangularReflectionMapping;
    scene.background=sky;scene.environment=sky;scene.environmentIntensity=.55;scene.fog=new T.FogExp2(0xbccbc9,.009);
    const light=new T.DirectionalLight(0xffe3b5,2.1);light.position.set(-6,9,4);scene.add(light,new T.HemisphereLight(0xddeeff,0xaf9b79,1.65));
    const maps=await Promise.all(['sand.jpg','sand-normal.jpg','sand-rough.jpg'].map(f=>texture.loadAsync('../coast-game/'+f)));
    const water=await shoreline(scene,loader,sky,...maps);
    const figures=[];
    for(const [i,id] of modelIds.entries()) {
      report('Pobieranie postaci '+(i+1)+' z 2…');
      const gltf=await loader.loadAsync('../models/'+id+'/'+id+'.glb', event=>{
        report('Postać '+(i+1)+' z 2 · '+Math.round(event.loaded/1048576)+' MiB');
      });
      const entry=character(gltf.scene,i);scene.add(entry.body);figures.push(entry);
    }
    const ringGeo=new T.TorusGeometry(1,.045,8,54), orbGeo=new T.SphereGeometry(1,20,14);
    const effects=colours.map(c=>new T.MeshBasicMaterial({color:c,transparent:true,toneMapped:false,depthWrite:false}));
    const orbs=[],rings=[],guards=[],shadows=[];
    for(let i=0;i<2;i++){
      const shadow=new T.Mesh(new T.PlaneGeometry(1.15,.65),new T.ShaderMaterial({transparent:true,depthWrite:false,
        vertexShader:'varying vec2 v;void main(){v=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
        fragmentShader:'varying vec2 v;uniform float opacity;void main(){float d=length((v-.5)*2.);gl_FragColor=vec4(.08,.11,.11,(1.-smoothstep(.15,1.,d))*opacity);}',uniforms:{opacity:{value:.36}}}));
      shadow.rotation.x=-Math.PI/2;scene.add(shadow);shadows.push(shadow);
      const guard=new T.Mesh(new T.SphereGeometry(.85,28,20,0,Math.PI*2,0,Math.PI),new T.MeshStandardMaterial({color:colours[i],emissive:colours[i],emissiveIntensity:.5,transparent:true,opacity:.20,depthWrite:false}));scene.add(guard);guards.push(guard);
    }
    for(let i=0;i<16;i++){const pulse=new T.Mesh(orbGeo,effects[0]),ring=new T.Mesh(ringGeo,effects[0]);scene.add(ring,pulse);orbs.push(pulse);rings.push(ring);}
    let state=match(),paused=false,oldTime=0,accumulator=0;
    if(new URLSearchParams(location.search).get('qa')==='1') {
      Object.defineProperty(renderer.domElement,'worldifactStatus',{get:()=>({
        paused,clock:state.clock,winner:state.winner,shots:state.shots.length,
        fighters:state.fighters.map(({x,y,facing,charge,pose,pulses,shield,hits})=>
          ({x,y,facing,charge,pose,pulses,shield,hits})),
        bones:figures.map(f=>f.bones),triangles:renderer.info.render.triangles
      })});
    }
    const curtain=$('#overlay');
    function togglePause(){if(state.winner)return;paused=!paused;curtain.hidden=!paused;$('#message').textContent='Pauza';$('#continue').textContent='Wznów';}
    const input=controls(togglePause);
    $('#pause').onclick=togglePause;$('#continue').onclick=()=>{if(state.winner){state=match();paused=false;curtain.hidden=true;}else togglePause();};
    function resize(){const w=window.innerWidth,h=window.innerHeight;renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}
    resize();window.addEventListener('resize',resize);
    const eye=new T.Vector3(),center=new T.Vector3();
    function frame(ms) {
      const elapsed=Math.min(.15,Math.max(0,(ms-oldTime)/1000));oldTime=ms;
      const cmd=input();
      if(!paused&&!state.winner){accumulator+=elapsed;while(accumulator>=1/60){tick(state,cmd,rival(state,1/60),1/60);accumulator-=1/60;}}
      const [a,b]=state.fighters;
      for(const [i,actor] of state.fighters.entries()) {
        figures[i].pose(actor);guards[i].visible=actor.guard;guards[i].position.set(actor.x,actor.y+1.03,0);guards[i].scale.set(.84,1.24,.83);
        shadows[i].position.set(actor.x+.09,.035,.03);shadows[i].scale.setScalar(1+actor.y*.16);shadows[i].material.uniforms.opacity.value=.36/(1+actor.y*.5);
      }
      orbs.forEach((mesh,i)=>{const s=state.shots[i];mesh.visible=!!s;if(s){mesh.material=effects[s.owner];mesh.position.set(s.x,s.y,.04);mesh.scale.set(.30,.11,.11);}});
      rings.forEach((mesh,i)=>{const s=state.sparks[i];mesh.visible=!!s;if(s){mesh.material=effects[s.owner];mesh.position.set(s.x,s.y,.40);mesh.scale.setScalar(.12+s.age*2.95);}});
      center.set((a.x+b.x)/2,(a.y+b.y)*.5+1.05,0);
      const distance=Math.max(4.8, (Math.abs(a.x-b.x)*.54+1.75)/(Math.tan(17*Math.PI/180)*camera.aspect), (Math.abs(a.y-b.y)*.56+1.58)/Math.tan(17*Math.PI/180));
      eye.set(center.x,center.y+.32,distance);
      camera.position.lerp(eye,camera.position.lengthSq()===0?1:1-Math.exp(-8*elapsed));camera.lookAt(center);
      if(!paused)water(state.clock);
      $('#left').value=a.shield;$('#right').value=b.shield;$('#clock').textContent=Math.ceil(state.remaining)+' s';$('#charge').textContent='Energia '+Math.round(a.charge)+'%';
      if(state.winner && curtain.hidden){curtain.hidden=false;$('#message').textContent={left:'Wygrywasz rundę',right:'Runda dla mechanika',draw:'Remis'}[state.winner];$('#continue').textContent='Rewanż';}
      renderer.render(scene,camera);
    }
    renderer.setAnimationLoop(frame);
  } catch(e){renderer.dispose();throw e;}
}
