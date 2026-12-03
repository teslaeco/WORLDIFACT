import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import worker from './worker.mjs';
const prefix='review/unreal-worldifact/20261202/music-v1/';
let reads=[];
const env={REVIEW_ASSETS:{get:async key=>{reads.push(['get',key]);return {size:2,httpEtag:'"abc"',body:'ok'};},head:async key=>{reads.push(['head',key]);return {size:2,httpEtag:'"abc"'};}}};
const request=(path,method='GET',host='worldifact.com')=>worker.fetch(new Request(`https://${host}${path}`,{method}),env);
assert.equal((await request('/test-unreal-worldifact')).status,308);
assert.equal((await request('/test-unreal-worldifact/')).status,200);
assert.equal(await (await request('/test-unreal-worldifact/','HEAD')).text(),'');
assert.equal((await request('/test-unreal-worldifact/','POST')).status,405);
for(const path of ['/review/ogrod-o-swicie','/test-unreal-worldifact/private','/test-unreal-worldifact/../../secret','/test-unreal-worldifact/%2e%2e/secret','/test-unreal-worldifact/constructor','/test-unreal-worldifact/__proto__'])assert.equal((await request(path)).status,404);
assert.equal((await request('/test-unreal-worldifact/','GET','unrelated.example')).status,404);
assert.equal(reads.length,2);assert.ok(reads.every(([,key])=>key.startsWith(prefix)));
assert.equal((await worker.fetch(new Request('https://worldifact.com/test-unreal-worldifact/'),{REVIEW_ASSETS:{get:async()=>null}})).status,503);

const template=await readFile(new URL('./worker.template.mjs',import.meta.url),'utf8');
const meta={type:'model/gltf-binary',parts:[{key:'private-parts/test/0.bin',size:3},{key:'private-parts/test/1.bin',size:2},{key:'private-parts/test/2.bin',size:4}],size:9,sha256:'a'.repeat(64)};
for(const [index,bytes] of [[1,2,3],[4,5],[6,7,8,9]].entries()){meta.parts[index].etag=createHash('md5').update(Uint8Array.from(bytes)).digest('hex');meta.parts[index].sha256=createHash('sha256').update(Uint8Array.from(bytes)).digest('hex');}
const source=template.replace('/*ALLOWLIST*/{}',JSON.stringify({'models/test/test.glb':meta}));
const multipart=(await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'))).default;
const url='https://worldifact.com/test-unreal-worldifact/models/test/test.glb';
function fixture(overrides={}){
 const calls=[],cancelled=[];const bytes=[[1,2,3],[4,5],[6,7,8,9]];
 const bucket={
  async head(key){calls.push(['head',key]);const index=meta.parts.findIndex(p=>prefix+p.key===key);assert.notEqual(index,-1);return {size:bytes[index].length,etag:meta.parts[index].etag};},
  async get(key,options){calls.push(['get',key]);const index=meta.parts.findIndex(p=>prefix+p.key===key);assert.notEqual(index,-1);assert.equal(options.onlyIf.etagMatches,meta.parts[index].etag);let offset=0;return {size:bytes[index].length,etag:meta.parts[index].etag,body:new ReadableStream({pull(controller){if(offset===bytes[index].length){controller.close();return;}controller.enqueue(Uint8Array.of(bytes[index][offset++]));},cancel(){cancelled.push(index);}},{highWaterMark:0})};},...overrides};
 return {calls,cancelled,bucket,env:{REVIEW_ASSETS:bucket}};
}
let f=fixture();let response=await multipart.fetch(new Request(url),f.env);
assert.equal(response.status,200);assert.equal(response.headers.get('Content-Length'),'9');assert.equal(response.headers.get('Content-Type'),'model/gltf-binary');
assert.equal(f.calls.filter(([op])=>op==='get').length,0,'body reads wait for consumption');
assert.deepEqual([...new Uint8Array(await response.arrayBuffer())],[1,2,3,4,5,6,7,8,9]);
assert.deepEqual(f.calls.filter(([op])=>op==='get').map(([,key])=>key),meta.parts.map(p=>prefix+p.key));
f=fixture();response=await multipart.fetch(new Request(url,{method:'HEAD'}),f.env);
assert.equal(response.headers.get('Content-Length'),'9');assert.equal(await response.text(),'');assert.equal(f.calls.filter(([op])=>op==='get').length,0);
assert.equal((await multipart.fetch(new Request('https://worldifact.com/test-unreal-worldifact/private-parts/test/0.bin'),f.env)).status,404);
assert.equal(f.calls.length,3,'private URL never touches bucket');
f=fixture();response=await multipart.fetch(new Request(url),f.env);const reader=response.body.getReader();await reader.read();await reader.cancel();
assert.deepEqual(f.cancelled,[0]);assert.equal(f.calls.filter(([op])=>op==='get').length,1,'cancellation never fetches following parts');
f=fixture({head:async()=>null});assert.equal((await multipart.fetch(new Request(url),f.env)).status,503);
f=fixture({head:async()=>({size:99})});assert.equal((await multipart.fetch(new Request(url),f.env)).status,503);
f=fixture({get:async()=>null});response=await multipart.fetch(new Request(url),f.env);await assert.rejects(response.arrayBuffer(),/Asset transfer interrupted/);
for(const bytes of [[1],[1,2,3,4]]){
 f=fixture({get:async()=>({size:3,etag:meta.parts[0].etag,body:new ReadableStream({start(c){c.enqueue(Uint8Array.from(bytes));c.close();}})})});
 response=await multipart.fetch(new Request(url),f.env);await assert.rejects(response.arrayBuffer(),/Asset transfer interrupted/);
}
f=fixture({head:async()=>({size:3,etag:'changed-same-size'})});assert.equal((await multipart.fetch(new Request(url),f.env)).status,503);
let staleBodyCancelled=false;
f=fixture({get:async()=>({size:3,etag:'changed-after-head',body:new ReadableStream({cancel(){staleBodyCancelled=true;}})})});
response=await multipart.fetch(new Request(url),f.env);await assert.rejects(response.arrayBuffer(),/Asset transfer interrupted/);assert.equal(staleBodyCancelled,true);
f=fixture({get:async()=>({size:3,etag:'changed-after-head'})});response=await multipart.fetch(new Request(url),f.env);await assert.rejects(response.arrayBuffer(),/Asset transfer interrupted/);
// Cancellation while an R2 fetch is pending must discard the late body.
let releaseGet, startedGet, lateCancel;
const getStarted=new Promise(resolve=>{startedGet=resolve;});
const lateCancelled=new Promise(resolve=>{lateCancel=resolve;});
f=fixture({get:()=>new Promise(resolve=>{releaseGet=resolve;startedGet();})});
response=await multipart.fetch(new Request(url),f.env);
const lateReader=response.body.getReader(),lateRead=lateReader.read();await getStarted;await lateReader.cancel();
releaseGet({size:3,etag:meta.parts[0].etag,body:new ReadableStream({cancel(){lateCancel();}})});
assert.equal((await lateRead).done,true);await lateCancelled;
// Cancellation during a pending part read must close both reader layers.
let startedRead, cancelledRead;
const readStarted=new Promise(resolve=>{startedRead=resolve;});
const readCancelled=new Promise(resolve=>{cancelledRead=resolve;});
f=fixture({get:async()=>({size:3,etag:meta.parts[0].etag,body:new ReadableStream({pull(){startedRead();return new Promise(()=>{});},cancel(){cancelledRead();}},{highWaterMark:0})})});
response=await multipart.fetch(new Request(url),f.env);
const blockedReader=response.body.getReader(),blockedRead=blockedReader.read();await readStarted;await blockedReader.cancel();
assert.equal((await blockedRead).done,true);await readCancelled;
console.log('PASS: host/path/method isolation; multipart exact bytes, metadata HEAD, private parts, backpressure, cancellation, missing/corrupt parts, pinned ETags and stale conditional GET');
