import test from 'node:test';
import assert from 'node:assert/strict';
import { webcrypto } from 'node:crypto';
import worker from './worker.mjs';

if (!globalThis.crypto) globalThis.crypto=webcrypto;
const base='https://worldifact.com/portal/games/unreal-studio/';
function gate(status=200, type='application/json') {
 return {async fetch(req){ assert.equal(req.url,'https://worldifact.com/portal/games/roblox-creator/plan.json');assert.equal(req.method,'HEAD');assert.notEqual(req.headers.get('Cookie'),null);return new Response(null,{status,headers:{'Content-Type':type}});}};
}
test('public login requires no authentication or pod wakeup',async()=>{
 const r=await worker.fetch(new Request(base),{});
 assert.equal(r.status,200); assert.match(await r.text(),/href="\/account" target="_blank" rel="noopener"/);
});
test('owner shell calls only pre-existing authoritative owner probe',async()=>{
 const r=await worker.fetch(new Request(base,{headers:{Cookie:'test=one'}}),{OWNER_GATE:gate()});
 assert.equal(r.status,200);assert.match(await r.text(),/Otwórz pulpit Epic/);
});
test('denied or deceptive owner responses never reach private paths',async()=>{
 for(const backend of [gate(403),gate(200,'text/html'),gate(302)]){
  for(const path of ['api/status','desktop/worldifact-vnc.html','desktop/app/ui.js']){
   const r=await worker.fetch(new Request(base+path,{headers:{Cookie:'test=one'}}),{OWNER_GATE:backend});
   assert.equal(r.status,401,path);
  }
 }
});
test('CSRF, unsafe origins, and GET cannot trigger a power operation',async()=>{
 for(const opts of [{method:'GET'},{method:'POST'},{method:'POST',headers:{Origin:'https://else.invalid','X-WF-Action':'desktop'}}]){
  const r=await worker.fetch(new Request(base+'api/start',opts),{});
  assert.ok([403,405].includes(r.status));
 }
 for(const ws of [{Origin:'https://other.invalid',Upgrade:'websocket'},{Origin:'https://worldifact.com'}]){
  assert.equal((await worker.fetch(new Request(base+'desktop/websockify',{headers:ws}),{})).status,403);
 }
});
test('unrelated paths, traversals, and alternate viewer endpoints stay inaccessible',async()=>{
 for(const path of ['desktop/api/contents','desktop/login','desktop/%2fwebsockify','desktop/app//broken.js','desktop/.local/secret','desktop/worldifact-vnc.html?host=foreign']){
  assert.ok([400,404].includes((await worker.fetch(new Request(base+path),{})).status));
 }
});
test('authenticated power action forwards no user material to the fixed destination',async()=>{
 const env={OWNER_GATE:gate(),EPIC_POWER:{fetch:async(url,opts)=>{
  assert.equal(url,'https://power.internal/start');assert.deepEqual(opts,{method:'POST'});return Response.json({state:'starting',startEnabled:false,secret:'omit'});
 }}};
 const r=await worker.fetch(new Request(base+'api/start',{method:'POST',headers:{Cookie:'test=one',Origin:'https://worldifact.com','X-WF-Action':'desktop'}}),env);
 assert.deepEqual(await r.json(),{state:'starting',startEnabled:false});
});
test('private static request pins its upstream, strips user secrets, and verifies the Ed25519 signature',async()=>{
 const pair=await crypto.subtle.generateKey('Ed25519',true,['sign','verify']);const key=Buffer.from(await crypto.subtle.exportKey('pkcs8',pair.privateKey)).toString('base64url');
 const old=globalThis.fetch;globalThis.fetch=async(url,opts)=>{
   assert.equal(url,'https://rivlq09il68ufe-8888.proxy.runpod.net/worldifact-edge/app/ui.js');
   const h=opts.headers;assert.equal(h.get('Cookie'),null);assert.equal(h.get('Authorization'),null);
   const nonce=h.get('X-WF-Nonce');assert.match(nonce,/^[a-f0-9]{24}$/);
   const msg=['WF-EPIC-1',h.get('X-WF-Time'),nonce,'GET','/worldifact-edge/app/ui.js'].join('\n');
   assert.ok(await crypto.subtle.verify('Ed25519',pair.publicKey,Buffer.from(h.get('X-WF-Signature'),'base64url'),new TextEncoder().encode(msg)));
   return new Response('hello',{headers:{'Content-Type':'text/javascript','Set-Cookie':'sensitive=fixture'}});
 };
 try{
  const r=await worker.fetch(new Request(base+'desktop/app/ui.js',{headers:{Cookie:'test=one','X-WF-Signature':'forged',Authorization:'fake'}}),{OWNER_GATE:gate(),EDGE_PRIVATE_KEY:key});
  assert.equal(r.status,200);assert.equal(r.headers.get('Set-Cookie'),null);assert.equal(await r.text(),'hello');
 }finally{globalThis.fetch=old;}
});
