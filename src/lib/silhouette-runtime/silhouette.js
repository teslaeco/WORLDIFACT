// Calibrated front + side constructive visual hull for isolated objects.
import {pack,finishGlb} from './finish.js';
import {surfaceMap} from './web-surface.js';
async function silhouette(photo){
 const im=new Image();im.src=photo.dataUrl;await im.decode();
 const ratio=Math.min(1,500/Math.max(im.width,im.height)),canvas=document.createElement('canvas');
 canvas.width=Math.max(1,Math.round(im.width*ratio));canvas.height=Math.max(1,Math.round(im.height*ratio));
 const ctx=canvas.getContext('2d',{willReadFrequently:true});ctx.drawImage(im,0,0,canvas.width,canvas.height);
 const w=canvas.width,h=canvas.height,px=ctx.getImageData(0,0,w,h).data;
 const refs=[[0,0],[w-1,0],[0,h-1],[w-1,h-1]].map(([x,y])=>px.slice(4*(y*w+x),4*(y*w+x)+3));
 const hasAlpha=[0,w-1,(h-1)*w,w*h-1].every(i=>px[4*i+3]<12);
 if(!hasAlpha&&refs.some(c=>c.some((v,i)=>Math.abs(v-refs[0][i])>48)))throw Error('Aby połączyć obrysy, użyj dwóch zdjęć całego obiektu na jednolitym tle.');
 const alpha=new Uint8Array(w*h);let l=w,r=-1,t=h,b=-1;
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){const i=y*w+x,p=4*i;if(hasAlpha?px[p+3]<96:refs.some(c=>(px[p]-c[0])**2+(px[p+1]-c[1])**2+(px[p+2]-c[2])**2<44**2))continue;alpha[i]=1;l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y)}
 if(r-l<10||b-t<10||l===0||r===w-1||t===0||b===h-1)throw Error('Na zdjęciu musi być widoczny margines tła wokół całego obiektu.');
 // Estimate unseen colours from row medians, so labels and faces cannot repeat on the back.
 const bands=Array.from({length:48},()=>[[],[],[]]);
 for(let y=t;y<=b;y+=2)for(let x=l;x<=r;x+=2){const i=y*w+x;if(!alpha[i])continue;
  const band=bands[Math.min(47,Math.floor(48*(b-y)/(b-t+1)))];for(let c=0;c<3;c++)band[c].push(px[4*i+c]);}
 const palette=bands.map(ch=>ch.map(a=>{a.sort((x,y)=>x-y);return a.length?a[a.length>>1]:125}));
 return {palette,aspect:(r-l)/(b-t),sample(u,v){const x=Math.round(l+u*(r-l)),y=Math.round(b-v*(b-t));if(x<0||x>=w||y<0||y>=h)return null;const i=y*w+x;return alpha[i]?px.subarray(i*4,i*4+3):null}};
}
export async function fromSilhouettes(photos,detail,pixels){
 const fp=photos.find(p=>p.view==='front'),sp=photos.find(p=>['left','right'].includes(p.view));
 if(!fp||!sp)throw Error('Oznacz zdjęcie przodu i zdjęcie boku tego samego obiektu.');
 const views=await Promise.all(photos.filter(p=>['front','back','left','right'].includes(p.view)).map(async p=>({direction:p.view,image:await silhouette(p)})));
 const front=views.find(v=>v.direction==='front').image,side=views.find(v=>v.direction===sp.view).image;
 const projection=(d,u,q)=>d==='front'?u:d==='back'?1-u:d==='left'?1-q:q;
 const divisions={basic:32,hq:52,full:76}[detail]||52,H=divisions,W=Math.max(8,Math.min(120,Math.round(H*front.aspect))),D=Math.max(8,Math.min(120,Math.round(H*side.aspect)));
 const W2=W+2,D2=D+2,H2=H+2,bits=new Uint8Array(W2*D2*H2),pos=[],clr=[],idx=[],verts=new Map();
 const at=(x,y,z)=>(y*D2+z)*W2+x;let count=0;
 for(let y=1;y<=H;y++)for(let z=1;z<=D;z++)for(let x=1;x<=W;x++){
  const v=(y-.5)/H,u=(x-.5)/W,q=(z-.5)/D;if(views.every(view=>view.image.sample(projection(view.direction,u,q),v))){bits[at(x,y,z)]=1;count++}
 }
 if(count<30)throw Error('Obrysy nie wyznaczają wspólnej bryły.');
 const linear=n=>{let s=n/255;return s<=.04045?s/12.92:((s+.055)/1.055)**2.4};
 function vertex(x,y,z){
  const key=(y*(D+1)+z)*(W+1)+x;if(verts.has(key))return verts.get(key);
  const u=x/W,v=y/H,q=z/D,p=pos.length/3;
  pos.push((u-.5)*front.aspect,v,(q-.5)*side.aspect);verts.set(key,p);return p;
 }
 const sides=[[-1,0,0,[[0,0,0],[0,0,1],[0,1,1],[0,1,0]]],[1,0,0,[[1,0,1],[1,0,0],[1,1,0],[1,1,1]]],[0,-1,0,[[0,0,0],[1,0,0],[1,0,1],[0,0,1]]],[0,1,0,[[0,1,1],[1,1,1],[1,1,0],[0,1,0]]],[0,0,-1,[[1,0,0],[0,0,0],[0,1,0],[1,1,0]]],[0,0,1,[[0,0,1],[1,0,1],[1,1,1],[0,1,1]]]];
 for(let y=1;y<=H;y++)for(let z=1;z<=D;z++)for(let x=1;x<=W;x++){if(!bits[at(x,y,z)])continue;for(const [dx,dy,dz,c] of sides){
  if(bits[at(x+dx,y+dy,z+dz)])continue;const face=c.map(([i,j,k])=>vertex(x-1+i,y-1+j,z-1+k));idx.push(face[0],face[1],face[2],face[0],face[2],face[3]);
 }}
 // Relax jagged voxel corners, retaining the two measured silhouettes within one sampling cell.
 const normals=new Float32Array(pos.length),neighbors=Array.from({length:pos.length/3},()=>new Set());
 for(let i=0;i<idx.length;i+=3)for(let j=0;j<3;j++){let a=idx[i+j],b=idx[i+(j+1)%3];neighbors[a].add(b);neighbors[b].add(a)}
 const p=Float32Array.from(pos);for(let i=0;i<neighbors.length;i++)for(let k=0;k<3;k++){
  let sum=0;for(const j of neighbors[i])sum+=pos[3*j+k];p[3*i+k]=pos[3*i+k]*.45+.55*sum/neighbors[i].size;
 }
 for(let i=0;i<idx.length;i+=3){let a=3*idx[i],b=3*idx[i+1],c=3*idx[i+2];let ux=p[b]-p[a],uy=p[b+1]-p[a+1],uz=p[b+2]-p[a+2],vx=p[c]-p[a],vy=p[c+1]-p[a+1],vz=p[c+2]-p[a+2];for(const j of [a,b,c]){normals[j]+=uy*vz-uz*vy;normals[j+1]+=uz*vx-ux*vz;normals[j+2]+=ux*vy-uy*vx}}
 const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];for(let i=0;i<p.length;i+=3){let norm=Math.hypot(...normals.subarray(i,i+3))||1;for(let j=0;j<3;j++){normals[i+j]/=norm;min[j]=Math.min(min[j],p[i+j]);max[j]=Math.max(max[j],p[i+j])}}
 // Only a source camera with positive incidence can contribute an observed feature.
 const axes={front:[0,1],back:[0,-1],left:[-1,0],right:[1,0]};
 for(let i=0;i<p.length;i+=3){
  const u=pos[i]/front.aspect+.5,v=pos[i+1],q=pos[i+2]/side.aspect+.5;
  const color=[0,0,0],unseen=[0,0,0];let total=0,confidence=0;
  for(const view of views){
   const fallback=view.image.palette[Math.min(47,Math.max(0,Math.floor(v*48)))];
   const axis=axes[view.direction],dot=normals[i]*axis[0]+normals[i+2]*axis[1];
   for(let c=0;c<3;c++)unseen[c]+=fallback[c]/views.length;
   if(dot<=.16)continue;
   const sample=view.image.sample(projection(view.direction,u,q),v);if(!sample)continue;
   const f=Math.min(1,(dot-.16)/.62),weight=f*f*(3-2*f);
   for(let c=0;c<3;c++)color[c]+=weight*sample[c];
   total+=weight;confidence=Math.max(confidence,weight);
  }
  for(let c=0;c<3;c++)clr.push(linear(total?unseen[c]*(1-confidence)+color[c]*confidence/total:unseen[c]));
 }
 const arrays=[p,normals,Float32Array.from(clr),Uint32Array.from(idx)],chunks=arrays.map(a=>new Uint8Array(a.buffer));let len=0;
 const g={asset:{version:'2.0',generator:'WORLDIFACT • przecięcie obrysów',extras:{referenceViews:views.map(v=>v.direction),dimensions:'normalized',projection:'outward normal weighted; unseen surfaces use inferred material colours'}},scene:0,scenes:[{nodes:[0]}],nodes:[{mesh:0,name:'Bryła z zadanych obrysów'}],meshes:[{primitives:[{attributes:{POSITION:0,NORMAL:1,COLOR_0:2},indices:3,material:0}]}],materials:[{name:'Photographic vertex colour',pbrMetallicRoughness:{metallicFactor:0,roughnessFactor:.65}}],bufferViews:chunks.map(a=>{const off=len;len+=a.length;return {buffer:0,byteOffset:off,byteLength:a.length}}),accessors:arrays.map((a,i)=>({bufferView:i,componentType:i===3?5125:5126,type:i===3?'SCALAR':'VEC3',count:a.length/(i===3?1:3),...(i===0?{min,max}:{})})),buffers:[{byteLength:len}]};
 return new Blob([await finishGlb(pack(g,chunks),pixels,surfaceMap)],{type:'model/gltf-binary'});
}
