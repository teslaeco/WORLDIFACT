// Embed physical surface detail in an existing GLB without discarding its images or animations.
const encoder=new TextEncoder(), decoder=new TextDecoder();
function family(name,metallic) {
 const n=name.toLowerCase();
 if(/wood|drew|buk|orzech|szyp|cap natural|czapeczka/.test(n))return 'wood';
 if(/stone|sandstone|pias|rock|terrain|hipsomet/.test(n))return 'stone';
 if(/woven|textile|fabric|niciemny|tkanin/.test(n))return 'fabric';
 if(/metal|silver|alu|minium|brass|bronze|złot|gold|srebro|stal|steel|poler/.test(n)||metallic>.7)return 'metal';
 return 'polymer';
}
export function readGlb(bytes){
 const v=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
 if(bytes.length<28||v.getUint32(0,true)!==0x46546c67||v.getUint32(4,true)!==2||v.getUint32(8,true)!==bytes.length)throw Error('Niepoprawny plik GLB.');
 const n=v.getUint32(12,true),at=20+n;
 if(at+8>bytes.length||v.getUint32(at+4,true)!==0x004e4942)throw Error('Brak osadzonej geometrii.');
 return {g:JSON.parse(decoder.decode(bytes.subarray(20,at))),bin:bytes.subarray(at+8)};
}
export function pack(g,chunks){
 const raw=encoder.encode(JSON.stringify(g)),jn=(raw.length+3)&~3,bn=(chunks.reduce((n,c)=>n+c.length,0)+3)&~3;
 const out=new Uint8Array(28+jn+bn),v=new DataView(out.buffer);
 for(const [o,n] of [[0,0x46546c67],[4,2],[8,out.length],[12,jn],[16,0x4e4f534a],[20+jn,bn],[24+jn,0x004e4942]])v.setUint32(o,n,true);
 out.fill(32,20,20+jn);out.set(raw,20);let p=28+jn;for(const chunk of chunks){out.set(chunk,p);p+=chunk.length}return out;
}
export async function finishGlb(bytes,size,getMap){
 if(![1024,4096,8192].includes(size))throw Error('Nieobsługiwany rozmiar tekstury.');
 const {g,bin}=readGlb(bytes),chunks=[bin];let length=bin.length;
 const add=(data)=>{const pad=(4-length%4)%4;if(pad){chunks.push(new Uint8Array(pad));length+=pad}const offset=length;length+=data.byteLength;chunks.push(data);return g.bufferViews.push({buffer:0,byteLength:data.byteLength,byteOffset:offset})-1};
 const groups=new Map(),assigned=new Set();
 for(const mesh of g.meshes)for(const p of mesh.primitives){
  const m=g.materials?.[p.material];if(!m||m.normalTexture||m.alphaMode==='BLEND'||m.extensions?.KHR_materials_unlit||m.emissiveFactor?.some(c=>c>.05))continue;
  if(p.attributes.TEXCOORD_0===undefined){
   const ac=g.accessors[p.attributes.POSITION],view=g.bufferViews[ac.bufferView];
   if(ac.componentType!==5126||ac.sparse||!view||view.buffer!==0||!ac.min||!ac.max)continue;
   // Cylindrical unwrap for surfaces exported without UVs. Respect buffer strides.
   const dv=new DataView(bin.buffer,bin.byteOffset,bin.byteLength),uv=new Float32Array(ac.count*2),mid=ac.min.map((a,k)=>(a+ac.max[k])/2);
   const span=ac.max.map((a,k)=>Math.max(1e-9,a-ac.min[k]));
   for(let i=0;i<ac.count;i++){const k=(view.byteOffset||0)+(ac.byteOffset||0)+i*(view.byteStride||12);
    const x=(dv.getFloat32(k,true)-mid[0])/span[0],y=(dv.getFloat32(k+4,true)-mid[1])/span[1],z=(dv.getFloat32(k+8,true)-mid[2])/span[2];uv[i*2]=.5+Math.atan2(z,x)/(2*Math.PI);uv[i*2+1]=.5+Math.atan2(y,Math.hypot(x,z))/Math.PI;
   }
   p.attributes.TEXCOORD_0=g.accessors.push({bufferView:add(new Uint8Array(uv.buffer)),componentType:5126,count:ac.count,type:'VEC2'})-1;
  }
  assigned.add(p.material);
 }
 for(const i of assigned){
  const m=g.materials[i],kind=family(m.name||'',m.pbrMetallicRoughness?.metallicFactor??0);
  if(!groups.has(kind)){
   const jpg=await getMap(kind,size);
   const png=jpg[0]===137&&jpg[1]===80;
   if(jpg.length<12||(!png&&(jpg[0]!==255||jpg[1]!==216)))throw Error('Brak mapy materiałowej '+size+' px.');
   g.images??=[];g.textures??=[];const idx=g.images.push({name:kind+' | '+size+' px',mimeType:png?'image/png':'image/jpeg',bufferView:add(jpg)})-1;
   groups.set(kind,g.textures.push({source:idx})-1);
  }
  m.normalTexture={index:groups.get(kind),scale:kind==='wood'?.45:kind==='stone'?.60:.32};
 }
 if(!assigned.size)throw Error('Model ma własne mapy normalnych lub wyłącznie materiały przezroczyste. Zachowano oryginał.');
 g.buffers[0].byteLength=length;g.asset.extras={...g.asset.extras,worldifactSurfacePixels:size};return pack(g,chunks);
}
