import * as T from 'three';
import {floor,roadY,railY,sand,SEA,ROAD,RAIL} from './simulation.mjs';
const colorMat=(color,roughness=.75,metalness=0)=>new T.MeshStandardMaterial({color,roughness,metalness});
const matrix=new T.Matrix4(),quat=new T.Quaternion(),vec=new T.Vector3(),scale=new T.Vector3(1,1,1);
function instances(scene,geo,material,locations){
 const batch=new T.InstancedMesh(geo,material,locations.length);locations.forEach(([x,y,z],i)=>batch.setMatrixAt(i,matrix.compose(vec.set(x,y,z),quat,scale)));batch.receiveShadow=true;scene.add(batch);return batch;
}
function ribbon(scene,xStart,xEnd,z,width,height,material){
 const positions=[],uv=[],indices=[];
 for(let x=xStart;x<=xEnd;x+=2){for(const d of [-1,1]){positions.push(x,height(x),z+d*width/2);uv.push(x/4,(d+1)/2);}const i=positions.length/3-2;if(i)indices.push(i-2,i-1,i,i,i-1,i+1);}
 const geo=new T.BufferGeometry();geo.setAttribute('position',new T.Float32BufferAttribute(positions,3));geo.setAttribute('uv',new T.Float32BufferAttribute(uv,2));geo.setIndex(indices);geo.computeVertexNormals();const mesh=new T.Mesh(geo,material);mesh.receiveShadow=true;scene.add(mesh);return mesh;
}
export function buildRoutes(scene,textures){
 const road=colorMat(0x3c4344,.96),ledge=colorMat(0x898b7d),gravel=colorMat(0x747369),rail=colorMat(0x898e8e,.36,.72),ties=colorMat(0x62635b,.84),paint=colorMat(0xe4d9b6);
 road.color.set(0xc9c9c9);road.map=textures.asphalt;
 ribbon(scene,-204,204,ROAD,7.1,x=>roadY(x)-.02,ledge);ribbon(scene,-204,204,ROAD,6.5,roadY,road);
 for(const side of [-3.02,3.02])ribbon(scene,-204,204,ROAD+side,.08,x=>roadY(x)+.012,paint);
 const stripes=[];for(let x=-200;x<=200;x+=6)stripes.push([x,roadY(x)+.02,ROAD]);instances(scene,new T.BoxGeometry(2.4,.012,.09),paint,stripes);
 ribbon(scene,-204,204,RAIL,4.6,x=>railY(x)-.1,gravel);
 const sleepers=[];for(let x=-204;x<=204;x+=.69)sleepers.push([x,railY(x),RAIL]);instances(scene,new T.BoxGeometry(.21,.17,2.7),ties,sleepers);
 for(const side of [-.75,.75]){ribbon(scene,-204,204,RAIL+side,.17,x=>railY(x)+.115,rail);ribbon(scene,-204,204,RAIL+side,.085,x=>railY(x)+.17,rail);}
 const deck=colorMat(0x89938d,.88),warning=colorMat(0xf4c23c,.75);ribbon(scene,-7,13,RAIL-3.15,2.5,x=>railY(x)+.37,deck);ribbon(scene,-7,13,RAIL-2.1,.12,x=>railY(x)+.39,warning);
 // Continue the back of the survey beyond the railway as a rolling coastal hinterland.
 const land=new T.PlaneGeometry(960,430,230,135);land.rotateX(-Math.PI/2);
 const lp=land.attributes.position,lt=land.attributes.uv;
 for(let i=0;i<lp.count;i++){
   const x=lp.getX(i),z=lp.getZ(i)+245,blend=Math.min(1,Math.max(0,(z-30)/36));
   const hills=6.2+(9+4*Math.sin(x*.022))*Math.pow(.5+.5*Math.sin(z*.027+x*.006),2)+1.8*Math.sin(x*.065+z*.042);
   lp.setY(i,sand(x,30)*(1-blend)+hills*blend-.025);lp.setZ(i,z);lt.setXY(i,x/30,-z/30);
 }
 land.computeVertexNormals();scene.add(new T.Mesh(land,new T.MeshStandardMaterial({map:textures.sand,color:0x84905e,roughness:.99})));
 // Beach extension slopes continuously below the water, making actual underwater movement possible.
 const seabed=new T.PlaneGeometry(490,146,156,100);seabed.rotateX(-Math.PI/2);const pos=seabed.attributes.position;const suv=seabed.attributes.uv;
 for(let i=0;i<pos.count;i++){const x=pos.getX(i),z=pos.getZ(i)-113;pos.setY(i,sand(x,z));pos.setZ(i,z);suv.setXY(i,x/30,-z/30);}seabed.computeVertexNormals();scene.add(new T.Mesh(seabed,new T.MeshStandardMaterial({map:textures.sand,normalMap:textures.sandNormal,normalScale:new T.Vector2(.65,.65),roughnessMap:textures.sandRough,roughness:1})));
}
export function waterSurface(scene,sky){
 const geo=new T.PlaneGeometry(1100,600,180,92);geo.rotateX(-Math.PI/2);geo.translate(0,SEA,-329);
 const uniforms={t:{value:0},sky:{value:sky}};
 const mat=new T.ShaderMaterial({side:T.DoubleSide,transparent:true,uniforms,vertexShader:`
 varying vec3 wp; uniform float t;
 float wave(vec2 p){return .17*sin(dot(p,vec2(.061,.17))+t*.85)+.062*sin(dot(p,vec2(.14,-.22))+t*.67)+.028*sin(p.y*.7+t*1.7);}
 void main(){wp=position;wp.y+=wave(position.xz)*smoothstep(0.,18.,-position.z-34.);gl_Position=projectionMatrix*viewMatrix*vec4(wp,1.);}`,
 fragmentShader:`varying vec3 wp;uniform float t;uniform sampler2D sky;
 void main(){vec2 p=wp.xz;float dx=.031*cos(dot(p,vec2(.061,.17))+t*.85)+.029*cos(p.x*.83+p.y*1.15+t*2.1);float dz=.057*cos(dot(p,vec2(.061,.17))+t*.85)+.028*cos(1.3*p.y+.6*p.x+t*2.)+.022*cos(2.8*p.y+t*2.4);
 vec3 n=normalize(vec3(-dx,1.,-dz)),v=normalize(cameraPosition-wp);vec3 ray=reflect(-v,n);vec2 uv=vec2(atan(ray.z,ray.x)*.15915494+.5,asin(clamp(ray.y,-1.,1.))*.31830989+.5);vec3 reflected=texture2D(sky,uv).rgb;
 float f=.05+.82*pow(1.-clamp(dot(v,n),0.,1.),3.);float deep=smoothstep(0.,13.,-wp.z-32.);vec3 water=mix(vec3(.08,.34,.31),vec3(.015,.13,.16),deep);
 float foam=(1.-smoothstep(.06,.25,abs(sin(.40*p.y+.57*sin(.16*p.x)+t*.60))))*(1.-smoothstep(3.,9.,abs(p.y+37.)))*(.6+.4*sin(p.x*3.+p.y));
 vec3 c=mix(water,reflected,f)+foam*.43+pow(max(dot(reflect(-normalize(vec3(-.4,.75,-.5)),n),v),0.),115.)*.6;
 if(!gl_FrontFacing)c=mix(vec3(.012,.13,.15),reflected,.2);gl_FragColor=vec4(c,mix(.66,.94,deep));
 #include <tonemapping_fragment>
 #include <colorspace_fragment>
 }`});const mesh=new T.Mesh(geo,mat);mesh.renderOrder=1;scene.add(mesh);return uniforms.t;
}
export function addDrone(scene){
 const group=new T.Group(),metal=colorMat(0x3d4e56,.32,.78),ceramic=colorMat(0xe6e1ce,.35,.35),copper=colorMat(0xb56b45,.31,.73),glow=new T.MeshStandardMaterial({color:0xffa66a,emissive:0xff633f,emissiveIntensity:2});
 const body=new T.Mesh(new T.SphereGeometry(.36,32,22),metal);body.scale.set(1,.65,1);group.add(body);
 for(let j=0;j<3;j++){const ring=new T.Mesh(new T.TorusGeometry(.41+j*.035,.022,10,70),j===1?glow:copper);ring.rotation.x=Math.PI/2+.12*j;group.add(ring);}
 const rotors=[];for(let k=0;k<3;k++){const arm=new T.Group();arm.rotation.y=k*2*Math.PI/3;group.add(arm);const link=new T.Mesh(new T.BoxGeometry(.12,.08,.62),ceramic);link.position.z=.5;arm.add(link);const duct=new T.Mesh(new T.TorusGeometry(.28,.045,14,56),metal);duct.position.z=.77;duct.rotation.x=Math.PI/2;arm.add(duct);const rotor=new T.Group();rotor.position.z=.77;arm.add(rotor);for(let j=0;j<5;j++){const blade=new T.Mesh(new T.SphereGeometry(1,16,10),copper);blade.scale.set(.052,.014,.15);const lead=new T.Group();lead.rotation.y=1.257*j;blade.position.z=.12;lead.add(blade);rotor.add(lead);}rotors.push(rotor);}
 const lens=new T.Mesh(new T.SphereGeometry(.15,24,18),glow);lens.position.z=-.28;group.add(lens);scene.add(group);return {group,rotors};
}
