import * as T from '../vendor/three.module.js';
export function buildCandle(canvas) {
  const r=new T.WebGLRenderer({canvas,antialias:true,alpha:false,powerPreference:'low-power'});
  r.setPixelRatio(Math.min(window.devicePixelRatio||1,1.6));r.shadowMap.enabled=true;r.shadowMap.type=T.PCFSoftShadowMap;
  r.toneMapping=T.ACESFilmicToneMapping;r.toneMappingExposure=1.20;
  const scene=new T.Scene();scene.background=new T.Color(0x262822);
  const camera=new T.PerspectiveCamera(33,1,.004,6);camera.position.set(.23,.185,.34);camera.lookAt(0,.058,0);
  const mat=(c,rough=.62,metal=0)=>new T.MeshStandardMaterial({color:c,roughness:rough,metalness:metal});
  function mesh(geo,material,parent=scene){const o=new T.Mesh(geo,material);o.castShadow=true;o.receiveShadow=true;parent.add(o);return o;}
  function box(x,y,z,w,h,d,m){const o=mesh(new T.BoxGeometry(w,h,d),m);o.position.set(x,y,z);return o;}
  const wax=mat(0xeec985,.44),brass=mat(0xc39956,.31,.79),black=mat(0x24231b,.91),liquid=mat(0xc59b52,.18);
  const brown=mat(0x79593c,.72),felt=mat(0x3e594a,.93),tape=mat(0xbcaa82),thread=mat(0x90624c,.83);
  box(0,-.009,0,.58,.018,.39,brown);
  box(-.10,.001,-.049,.13,.002,.11,felt);
  box(.110,.0015,-.06,.098,.003,.012,tape);
  for(let i=0;i<20;i++){const sz=i%2===0?.005:.003;box(.067+i*.0045,.00305,-.065+sz/2,.00045,.00022,sz,black);}
  const unit=new T.CylinderGeometry(.00048,.00048,1,5);
  const stitching=new T.InstancedMesh(unit,thread,52),matrix=new T.Matrix4(),quat=new T.Quaternion(),up=new T.Vector3(0,1,0),pos=new T.Vector3(),scale=new T.Vector3();
  quat.setFromUnitVectors(up,new T.Vector3(1,0,0));
  for(let i=0;i<52;i++){pos.set(-.16+(i%26)*.0048,.0024,-.096+Math.floor(i/26)*.096);scale.set(1,.0026,1);matrix.compose(pos,quat,scale);stitching.setMatrixAt(i,matrix);}
  stitching.castShadow=true;scene.add(stitching);
  // The spun saucer, varying rim and tapered melt paths share the Blender profile in metres.
  const tau=Math.PI*2,N=128,drips=[[.36,.0095,.15],[.98,.019,.11],[1.89,.004,.20],[2.40,.012,.13],[3.56,.007,.16],[4.15,.034,.075],[4.88,.012,.10],[5.53,.022,.12]];
  const ga=(a,c,w)=>Math.exp(-Math.pow(Math.atan2(Math.sin(a-c),Math.cos(a-c))/w,2));
  const rim=a=>.096+.003*Math.sin(3*a+.5)+.0022*Math.sin(5*a-.2)+.0014*Math.cos(7*a);
  const side=a=>.033+.00047*Math.sin(4*a+.6)+.00032*Math.cos(7*a);
  const drip=a=>.0018+drips.reduce((t,[c,h,w])=>t+h*ga(a,c,w),0);
  const bead=a=>.0004+drips.reduce((t,[c,h,w])=>t+.0012*ga(a,c,w*1.6),0);
  const fixed=(rd,y)=>(()=>[rd,y,0,0]);
  function shell(curves,material,parent=scene) {
    const pos=[],idx=[];
    for(let row=0;row<curves.length;row++)for(let j=0;j<N;j++){const a=j*tau/N,[rd,y,dx=0,dz=0]=curves[row](a);pos.push(rd*Math.cos(a)+dx,y,-rd*Math.sin(a)+dz);
      if(row){const l=(row-1)*N+j,m=(row-1)*N+(j+1)%N,h=l+N,k=m+N;idx.push(l,m,h,m,k,h);}}
    const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(pos,3));g.setIndex(idx);g.computeVertexNormals();return mesh(g,material,parent);
  }
  const saucer=[[.00001,.0014],[.021,.0014],[.022,.0005],[.034,.0005],[.035,.0014],[.039,.002],[.047,.0045],[.053,.009],[.055,.0117],[.0545,.013],[.053,.0134],[.0521,.0125],[.05,.0104],[.046,.008],[.039,.0058],[.032,.0046],[.00001,.0046]];shell(saucer.map(p=>fixed(...p)),brass);
  const profile=[fixed(.00001,.0047),a=>[side(a)*.95,.005],a=>[side(a),.007]];
  for(let j=1;j<20;j++){const u=j/20;profile.push(a=>[side(a)+.00018*Math.sin(6*a+4*u)+.00007*Math.sin(25*a+u),.007+u*(rim(a)-drip(a)-.007)]);}
  for(const [g,t] of [[0,1.05],[.6,1.01],[1,.98],[1.3,.93],[1.25,.85],[.85,.62],[.2,.15],[0,0]])profile.push(a=>[side(a)+g*bead(a),rim(a)-drip(a)*t]);
  for(const [rd,d] of [[.031,.0003],[.029,.0014],[.027,.0035],[.025,.006],[.022,.009],[.019,.011],[.016,.0125],[.013,.014],[.01,.015]])profile.push(a=>[rd+.00025*Math.sin(3*a),rim(a)*rd/.033+(.096-d)*(1-rd/.033)-d*rd/.033]);
  profile.push(fixed(.00001,.0798));shell(profile,wax);
  shell([[.00001,.0811],[.004,.08125],[.009,.08132],[.014,.0815],[.017,.0818],[.019,.08205]].map(p=>fixed(...p)),liquid);
  for(let q=0;q<3;q++){const pts=[];for(let j=0;j<=60;j++){const t=j/60,a=t*4*tau+q*tau/3;pts.push(new T.Vector3(.00042*Math.cos(a)+.0029*t*t,.0805+.0148*t,-.00042*Math.sin(a)+.0003*t));}mesh(new T.TubeGeometry(new T.CatmullRomCurve3(pts),60,.00039,6,false),black);}
  const flames=new T.Group();scene.add(flames);flames.position.set(.0022,.0934,0);
  function flame(ra,h,b,ofs,color){const p=[];for(let j=0;j<55;j++){const t=j/54;p.push(a=>[Math.max(.000002,ra*Math.pow(Math.sin(Math.PI*t),.7)*(1.27-.78*t))*(1+.047*Math.sin(3*a+t*3)),h*t,b*t*t,ofs-.00048*Math.sin(t*3)]);}
    const o=shell(p,new T.MeshBasicMaterial({color,toneMapped:false}),flames);o.castShadow=false;o.receiveShadow=false;}
  flame(.005,.024,.0057,0,0xffa548);flame(.0026,.015,.0037,.0030,0xffe3a5);
  const point=new T.PointLight(0xffac65,.073,.60,2);point.position.set(.003,.110,.001);point.castShadow=true;point.shadow.mapSize.set(512,512);point.shadow.camera.near=.008;point.shadow.camera.far=.65;point.shadow.bias=-.00007;point.shadow.normalBias=.00025;scene.add(point);
  const ambient=new T.HemisphereLight(0xa2bcd5,0x83634f,.26);scene.add(ambient);
  const rimLight=new T.DirectionalLight(0xb4c1d7,.60);rimLight.position.set(-.2,.3,-.3);scene.add(rimLight);
  let lit=true,shown=false,handle=0,previousWidth=0,previousHeight=0;const reduced=matchMedia('(prefers-reduced-motion:reduce)');
  const render=ms=>{handle=0;if(!shown||document.hidden)return;
    const t=ms*.001,v=reduced.matches?0:Math.sin(t*10.3)*.5+Math.sin(t*17.9)*.21+Math.sin(t*5.1)*.29;
    flames.rotation.z=v*.042;flames.scale.y=1+v*.037;point.intensity=lit?.073*(1+v*.093):0;flames.visible=lit;
    const {width,height}=canvas.getBoundingClientRect();if(width&&height){const w=Math.round(width),h=Math.round(height);if(w!==previousWidth||h!==previousHeight){r.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();previousWidth=w;previousHeight=h;}r.render(scene,camera);}
    if(lit&&!reduced.matches)handle=requestAnimationFrame(render);};
  const refresh=()=>{if(!handle)handle=requestAnimationFrame(render);};new ResizeObserver(refresh).observe(canvas);document.addEventListener('visibilitychange',refresh);reduced.addEventListener('change',refresh);
  return {setShown(v){shown=v;refresh();},setLit(v){lit=v;refresh();}};
}
