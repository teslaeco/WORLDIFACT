const enc = new TextEncoder();
const MAX = 8192;
const protocol = ['2025-11-25','2025-06-18','2025-03-26'];
const preset = ['coast','valley','island'];
const cols = ['teal','blue','amber'];
const n = (min,max,from='integer') => ({type:from,minimum:min,maximum:max});
const e = (...values) => ({type:'string',enum:values});
const spec = {
  create_model:{properties:{shape:e('box','tower'),width:n(10,3000),depth:n(10,3000),height:n(10,3000)}, ext:'glb',mime:'model/gltf-binary',description:'Build a real procedural GLB box or tower in millimetres. No uploads, points or paid AI.'},
  create_world:{properties:{terrain:e(...preset),seed:n(1,65535)},ext:'glb',mime:'model/gltf-binary',description:'Build a real procedural terrain GLB with vertex colours. Fictional terrain, not satellite data.'},
  create_game:{properties:{terrain:e(...preset),seed:n(1,65535)},ext:'html',mime:'text/html; charset=utf-8',description:'Create an offline top-down HTML prototype with five sequential checkpoints, keyboard and touch.'},
  create_icon:{properties:{shape:e('gem','orbit'),color:e(...cols)},ext:'png',mime:'image/png',description:'Create a 64 by 64 animated PNG with 12 frames, no image-model calls.'}
};
const keys = Object.keys(spec);
const catalogue = keys.map(name=>({name,description:spec[name].description,inputSchema:{type:'object',properties:spec[name].properties,required:Object.keys(spec[name].properties),additionalProperties:false},annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false}}));
function validate(kind,arg) {
  if (!Object.hasOwn(spec,kind) || !arg || typeof arg!=='object' || Array.isArray(arg)) return false;
  const props=spec[kind].properties, names=Object.keys(props);
  return Object.keys(arg).length===names.length && names.every(k=>{
    if(!Object.hasOwn(arg,k))return false;
    const constraint=props[k], v=arg[k];
    return constraint.enum ? constraint.enum.includes(v) : Number.isSafeInteger(v) && v>=constraint.minimum && v<=constraint.maximum;
  });
}
function append(parts){
  const out=new Uint8Array(parts.reduce((a,b)=>a+b.length,0));let at=0;
  for(const p of parts){out.set(p,at);at+=p.length}return out;
}
function glb(pos,index,color){
  const bytes=new Uint8Array(pos.length*4+index.length*4+color.length*4), view=new DataView(bytes.buffer);
  pos.forEach((v,i)=>view.setFloat32(i*4,v,true));
  index.forEach((v,i)=>view.setUint32(pos.length*4+i*4,v,true));
  color.forEach((v,i)=>view.setFloat32((pos.length+index.length+i)*4,v,true));
  const mn=[Infinity,Infinity,Infinity],mx=[-Infinity,-Infinity,-Infinity];
  pos.forEach((x,i)=>{mn[i%3]=Math.min(mn[i%3],x);mx[i%3]=Math.max(mx[i%3],x)});
  const js=enc.encode(JSON.stringify({asset:{version:'2.0',generator:'WORLDIFACT Studio'},scene:0,scenes:[{nodes:[0]}],nodes:[{mesh:0}],meshes:[{primitives:[{attributes:{POSITION:0,COLOR_0:2},indices:1,material:0}]}],materials:[{doubleSided:true,pbrMetallicRoughness:{metallicFactor:.04,roughnessFactor:.78}}],buffers:[{byteLength:bytes.length}],bufferViews:[{buffer:0,byteOffset:0,byteLength:pos.length*4,target:34962},{buffer:0,byteOffset:pos.length*4,byteLength:index.length*4,target:34963},{buffer:0,byteOffset:(pos.length+index.length)*4,byteLength:color.length*4,target:34962}],accessors:[{bufferView:0,componentType:5126,count:pos.length/3,type:'VEC3',min:mn,max:mx},{bufferView:1,componentType:5125,count:index.length,type:'SCALAR'},{bufferView:2,componentType:5126,count:color.length/3,type:'VEC3'}]}));
  const jp=(js.length+3)&~3;
  const out=new Uint8Array(28+jp+bytes.length);const d=new DataView(out.buffer);
  for(const [off,val] of [[0,0x46546c67],[4,2],[8,out.length],[12,jp],[16,0x4e4f534a],[20+jp,bytes.length],[24+jp,0x004e4942]])d.setUint32(off,val,true);
  out.fill(32,20,20+jp);out.set(js,20);out.set(bytes,28+jp);return out;
}
function model(a){
  const p=[], c=[], idx=[];
  const tiers=a.shape==='tower'?[[0,1],[.6,1],[.6,.67],[1,.67]]:[[0,1],[1,1]];
  for(let i=0;i<tiers.length;i++){
    const [y,s]=tiers[i];
    for(const [x,z] of [[-1,-1],[1,-1],[1,1],[-1,1]]) {
      p.push(x*s*a.width/2000,y*a.height/1000,z*s*a.depth/2000);
      c.push(.09+i*.09,.53+i*.085,.81);
    }
    if(i>0)for(let j=0;j<4;j++){const v=(i-1)*4+j,u=(i-1)*4+(j+1)%4;idx.push(v,v+4,u, u,v+4,u+4);}
  }
  const top=(tiers.length-1)*4;idx.push(0,1,2,0,2,3,top,top+2,top+1,top,top+3,top+2);
  return glb(p,idx,c);
}
function world(a){
  const p=[],c=[],idx=[],side=23;
  const bias={coast:0,valley:1.9,island:3.1}[a.terrain], ph=a.seed*.618033988;
  for(let z=0;z<side;z++)for(let x=0;x<side;x++){
    const u=x/(side-1)*2-1,v=z/(side-1)*2-1;
    const base=a.terrain==='island'? 1-1.6*Math.hypot(u,v):a.terrain==='coast'? .34+u*.88:Math.abs(u-.27*Math.sin(v*2.7))-.24;
    const y=4*(base+.12*Math.sin(u*11+ph+bias)*Math.cos(v*10+ph)+.06*Math.sin((u+v)*18+ph));
    p.push(u*18,Math.max(-.25,y),v*18);
    c.push(...(y<0?[.06,.31,.52]:y<.56?[.76,.62,.31]:[.16+y*.065,.41+y*.045,.22]));
    if(z>0&&x>0){const k=z*side+x;idx.push(k-side-1,k-1,k-side, k-side,k-1,k);}
  }
  return glb(p,idx,c);
}
const be=(...values)=>{const a=new Uint8Array(values.length*4),d=new DataView(a.buffer);values.forEach((v,i)=>d.setUint32(4*i,v));return a};
const CRC=Uint32Array.from({length:256},(_,i)=>{let x=i;for(let j=0;j<8;j++)x=(x>>>1)^((x&1)?0xedb88320:0);return x});
function chunk(type,p){const data=append([enc.encode(type),p]);let c=0xffffffff;for(const v of data)c=(c>>>8)^CRC[(c^v)&255];return append([be(p.length),data,be((c^0xffffffff)>>>0)])}
function deflate(p){let a=1,b=0;for(const x of p){a=(a+x)%65521;b=(b+a)%65521}const l=p.length;return append([Uint8Array.of(0x78,1,1,l&255,l>>>8,255-(l&255),255-(l>>>8)),p,be(b*65536+a)])}
function icon(args){
 const size=64,frames=12,palette={teal:[13,211,179],blue:[75,157,255],amber:[255,184,63]}[args.color], chunks=[Uint8Array.of(137,80,78,71,13,10,26,10),chunk('IHDR',append([be(size,size),Uint8Array.of(8,3,0,0,0)])),chunk('PLTE',Uint8Array.of(0,0,0,...palette,...palette.map(x=>Math.min(x+55,255)))),chunk('tRNS',Uint8Array.of(0,255,255)),chunk('acTL',be(frames,0))];
 let seq=0;
 for(let f=0;f<frames;f++){
   const a=f*Math.PI/6, co=Math.cos(a),si=Math.sin(a),pix=new Uint8Array((1+size)*size);
   for(let y=0;y<size;y++)for(let x=0;x<size;x++){
     const u=(x-31.5)*co+(y-31.5)*si,v=-(x-31.5)*si+(y-31.5)*co;
     const r=Math.hypot(u,v), on=args.shape==='gem'?Math.abs(u)+Math.abs(v)*1.25<25:(r>17&&r<22)||Math.hypot(u-22,v)<6;
     if(on)pix[y*(size+1)+x+1]=(u+v<0?2:1);
   }
   chunks.push(chunk('fcTL',append([be(seq++,size,size,0,0),Uint8Array.of(0,1,0,5,0,0)])));
   const z=deflate(pix);chunks.push(f===0?chunk('IDAT',z):chunk('fdAT',append([be(seq++),z])));
 }
 chunks.push(chunk('IEND',new Uint8Array(0)));return append(chunks);
}
function game(a){
 const hue={coast:'#39aaba',valley:'#569a52',island:'#637dd3'}[a.terrain];
 const points=Array.from({length:5},(_,i)=>[19+18*i,19+((a.seed*(i+3)+i*17)%64)]);
 return enc.encode(`<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>WORLDIFACT: pięć punktów</title>
 <style>body{background:#121c24;color:white;max-width:620px;margin:18px auto;padding:12px;font:18px system-ui}svg{width:100%;height:auto;touch-action:none;border-radius:20px;display:block}button{font:inherit;padding:12px;margin:4px;min-width:50px;touch-action:manipulation}p{min-height:1.5em}</style>
 <h1>Pięć punktów</h1><p id="status" role="status">Punkt 1 z 5</p>
 <svg id="map" viewBox="0 0 100 100" aria-label="Mapa prototypu"><rect width="100" height="100" fill="${hue}"/><path d="M0 90 Q20 50 42 79 T100 42 V100 H0Z" fill="#204051" opacity=".55"/><g id="gates"></g><circle id="player" r="3" cx="8" cy="50" fill="#fff" stroke="#132539"/></svg>
 <div aria-label="Sterowanie"><button data-d="-2,0">←</button><button data-d="0,-2">↑</button><button data-d="0,2">↓</button><button data-d="2,0">→</button><button id="restart">Od nowa</button></div><p>Strzałki, WASD albo dotknięcie mapy.</p>
 <script>
 const gates=${JSON.stringify(points)};let x=8,y=50,k=0;const by=id=>document.getElementById(id);
 function show(){by('player').setAttribute('cx',x);by('player').setAttribute('cy',y);by('gates').replaceChildren(...gates.map(([gx,gy],i)=>{const c=document.createElementNS('http://www.w3.org/2000/svg','circle');for(const [a,b] of Object.entries({cx:gx,cy:gy,r:i===k?4:2.5,fill:i<k?'#143f27':i===k?'#ffe573':'#466376'})) c.setAttribute(a,b);return c}));by('status').textContent=k===5?'Meta: 5/5':'Punkt '+(k+1)+' z 5';}
 function go(nx,ny){x=Math.max(3,Math.min(97,nx));y=Math.max(3,Math.min(97,ny));if(k<5&&Math.hypot(x-gates[k][0],y-gates[k][1])<=5)k++;show()}
 const moves={ArrowLeft:[-2,0],ArrowRight:[2,0],ArrowUp:[0,-2],ArrowDown:[0,2],a:[-2,0],d:[2,0],w:[0,-2],s:[0,2]};
 document.addEventListener('keydown',e=>{const p=moves[e.key];if(p){e.preventDefault();go(x+p[0],y+p[1])}});
 document.querySelectorAll('[data-d]').forEach(b=>b.onclick=()=>{const p=b.dataset.d.split(',').map(Number);go(x+p[0],y+p[1])});
 by('map').onpointerdown=e=>{const box=by('map').getBoundingClientRect();go((e.clientX-box.left)*100/box.width,(e.clientY-box.top)*100/box.height)};
 by('restart').onclick=()=>{x=8;y=50;k=0;show()};show();
 </script></html>`);
}
const builders={create_model:model,create_world:world,create_game:game,create_icon:icon};
const baseHeaders={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'};
function json(j,status=200){return Response.json(j,{status,headers:baseHeaders})}
function failure(id,code,message){return json({jsonrpc:'2.0',id,error:{code,message}})}
async function bounded(request){
 const len=request.headers.get('content-length');if(len!==null&&Number(len)>MAX)throw new Error('size');
 const reader=request.body?.getReader();let count=0;if(!reader)throw new Error('empty');
 const parts=[];while(true){const {done,value}=await reader.read();if(done)break;count+=value.length;if(count>MAX){await reader.cancel();throw new Error('size')}parts.push(value)}
 return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(append(parts)));
}
function link(root,name,args){const u=new URL('/download/'+name,root);Object.keys(spec[name].properties).forEach(k=>u.searchParams.set(k,args[k]));return u.href}
export default {async fetch(req,env={}){
 const u=new URL(req.url);
 const root=env.PUBLIC_ORIGIN||u.origin;
 if(u.pathname==='/health'&&req.method==='GET')return json({app:'WORLDIFACT Studio',mode:'procedural-demo',providers:0,billableTools:false,storesUserData:false,version:'0.1.0'});
 if(u.pathname.startsWith('/download/')&&req.method==='GET'){
  const name=u.pathname.split('/')[2];if(u.pathname!=='/download/'+name||!Object.hasOwn(spec,name))return json({error:'not-found'},404);
  if(u.search.length>200)return json({error:'invalid-parameters'},400);
  const a=Object.fromEntries(u.searchParams);if(Object.keys(a).length!==Array.from(u.searchParams).length)return json({error:'invalid-parameters'},400);
  for(const key of Object.keys(spec[name].properties))if(spec[name].properties[key].type==='integer'&&/^\d{1,5}$/.test(a[key]??''))a[key]=Number(a[key]);
  if(!validate(name,a))return json({error:'invalid-parameters'},400);
  return new Response(builders[name](a),{headers:{...baseHeaders,'Content-Type':spec[name].mime,'Content-Disposition':'attachment; filename="worldifact-'+name.slice(7)+'.'+spec[name].ext+'"','Content-Security-Policy':"sandbox; default-src 'none'"}});
 }
 if(u.pathname==='/'&&req.method==='GET'){
   const fixtures={create_model:{shape:'tower',width:80,depth:40,height:120},create_world:{terrain:'island',seed:42},create_game:{terrain:'coast',seed:42},create_icon:{shape:'gem',color:'teal'}};
   const html='<!doctype html><html lang="pl"><meta name="viewport" content="width=device-width,initial-scale=1"><meta charset="utf-8"><title>WORLDIFACT Studio ‧ demo</title><style>body{margin:2rem auto;max-width:40rem;padding:1rem;font:1.1rem system-ui;background:#102031;color:#e5f4ff}a{color:#7cdeff}li{margin:.75rem 0}</style><h1>WORLDIFACT Studio</h1><p>Proste, parametryczne generowanie demonstracyjne. Bez konta, punktów i danych z Oracle.</p><ul>'+keys.map((k,i)=>'<li><a href="'+new URL(link(root,k,fixtures[k])).pathname+new URL(link(root,k,fixtures[k])).search.replaceAll('&','&amp;')+'">'+['Model wieży (GLB)','Teren wyspy (GLB)','Gra z pięcioma punktami (HTML)','Animowana ikona (PNG)'][i]+'</a></li>').join('')+'</ul><p>Plik gry otwórz po pobraniu. Teren jest fikcyjny, nie satelitarny.</p>';
   return new Response(html,{headers:{...baseHeaders,'Content-Type':'text/html; charset=utf-8','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"}});
 }
 if(u.pathname!=='/mcp')return json({error:'not-found'},404);
 if(req.method!=='POST')return new Response(null,{status:405,headers:{...baseHeaders,Allow:'POST'}});
 // No browser CORS. Allow the application origin only; machine clients omit Origin.
 const origin=req.headers.get('origin');if(origin&&origin!==root)return json({error:'forbidden-origin'},403);
 const version=req.headers.get('mcp-protocol-version');if(version&&!protocol.includes(version))return json({error:'protocol-version'},400);
 if(!/^application\/json(?:\s*;|$)/i.test(req.headers.get('content-type')||''))return json({error:'json-required'},415);
 let m;try{m=await bounded(req)}catch(err){return err.message==='size'?json({error:'request-too-large'},413):failure(null,-32700,'Parse error')}
 if(!m||Array.isArray(m)||m.jsonrpc!=='2.0'||typeof m.method!=='string')return failure(null,-32600,'Invalid Request');
 const has=Object.hasOwn(m,'id'),id=has?m.id:null;
 if(!has)return new Response(null,{status:202,headers:baseHeaders});
 if(typeof id!=='string'&&!Number.isSafeInteger(id))return failure(null,-32600,'Invalid request ID');
 const ok=result=>json({jsonrpc:'2.0',id,result});
 if(m.method==='initialize')return ok({protocolVersion:protocol.includes(m.params?.protocolVersion)?m.params.protocolVersion:protocol[0],capabilities:{tools:{}},serverInfo:{name:'worldifact-studio',version:'0.1.0'}});
 if(m.method==='ping')return ok({});
 if(m.method==='tools/list')return ok({tools:catalogue});
 if(m.method!=='tools/call')return failure(id,-32601,'Method not found');
 const {name,arguments:args}=m.params||{};
 if(!Object.hasOwn(spec,name))return failure(id,-32602,'Unknown tool');
 if(!validate(name,args))return ok({isError:true,content:[{type:'text',text:'Unsupported parameters. Use the exact tool schema. Do not send personal data.'}]});
 const url=link(root,name,args);
 return ok({content:[{type:'text',text:'Download: '+url+' — '+spec[name].description}],structuredContent:{downloadUrl:url,format:spec[name].ext,mode:'procedural-demo',costInWorldifactCredits:0}});
}};
