const test = require('node:test');
const assert = require('node:assert/strict');
const { Miniflare, convertV4MiniflareOptions } = require('miniflare');
const { readFileSync } = require('node:fs');
const { setTimeout: delay } = require('node:timers/promises');
const {join} = require('node:path');

const pod = 'cbg4qqz83e85rw';
const source = readFileSync(join(__dirname,'worker.mjs'),'utf8');
function fixtures({token=true,restore=true,budget='44',price=.623,locked=false,shortDeadline=false}={}) {
  let state = 'EXITED';
  const actions = [], restoreRequests=[];
  const provider = async req => {
    assert.equal(req.headers.get('Authorization'),'Bearer test');
    const root = 'https://api.runpod.io/v2/pods/'+pod;
    if (req.method==='GET' && req.url === root) {
      return Response.json({id:pod, status:state,actions:state==='EXITED'?['start']:['stop'], cost:price,locked,
        env:{SECRET_EXAMPLE:'sensitive-test-value'}});
    }
    assert.equal(req.url, root+'/action');
    const body = await req.json();
    actions.push(body.action);
    state = body.action === 'start' ? 'RUNNING' : 'EXITED';
    return Response.json({});
  };
  const coldRestore = async req => {
    if (req.method==='GET' && req.url==='https://restore.internal/capabilities') return Response.json({ready:true,pod});
    assert.equal(req.url,'https://restore.internal/restore');
    assert.equal(req.method,'POST');
    restoreRequests.push(req.headers.get('Idempotency-Key'));
    return Response.json({ready:true});
  };
  const mf = new Miniflare(convertV4MiniflareOptions({workers:[
    { name:'caller',compatibilityDate:'2026-06-01',modules:true,script:'export default {fetch(r,e){return e.POWER.fetch(r.url,{method:r.method})}}',
      serviceBindings:{POWER:{name:'power',entrypoint:'PortalPower'}}},
    { name:'power', modules:true,script:shortDeadline?source.replace('const SESSION = 30 * MINUTE;','const SESSION = 20;'):source,compatibilityDate:'2026-06-01',
      durableObjects:{LEASE:{className:'PowerLease',useSQLite:true}},
      bindings:{...(token ? {RUNPOD_API_KEY:'test'}:{}), REMAINING_CENTS:budget},
      outboundService:provider,serviceBindings:restore?{COLD_RESTORE:coldRestore}:{}}
  ]}));
  return {mf,actions,restoreRequests,call:async(path,method='GET')=>{const r=await mf.dispatchFetch('https://power.internal'+path,{method});if(r.status>=500)throw Error(await r.text());return r}};
}
test('privileged entrypoint rejects alternate verbs, query, and untrusted origin; default entrypoint is inert',async t=>{
  const {mf,actions,call}=fixtures();t.after(()=>mf.dispose());
  const publicService=await mf.getWorker('power');
  assert.equal((await publicService.fetch('https://power.internal/start',{method:'POST'})).status,404);
  for(const [path,method] of [['/start','GET'],['/status','POST'],['/start?pod=1','POST'],['/other','POST']])
    assert.equal((await call(path,method)).status,404);
  assert.equal((await mf.dispatchFetch('https://elsewhere.invalid/start',{method:'POST'})).status,404);
  assert.deepEqual(actions,[]);
});
for(const [name,options] of [['token missing',{token:false}],['restore absent',{restore:false}],['unknown remainder',{budget:''}],
  ['insufficient remainder',{budget:'43'}],['rate changed',{price:.67}],['pod locked',{locked:true}]]) {
  test(name+' prevents a paid start',async t=>{
    const {mf,call,actions}=fixtures(options);t.after(()=>mf.dispose());
    const result=await (await call('/start','POST')).json();
    assert.equal(result.startEnabled,false);
    assert.deepEqual(actions,[]);
  });
}
test('concurrent starts charge one session; restore runs; explicit stop occurs by independent alarm',async t=>{
  const {mf,call,actions,restoreRequests}=fixtures();t.after(()=>mf.dispose());
  const status=await (await call('/status')).json();
  assert.deepEqual(status,{state:'stopped',startEnabled:true});
  assert.deepEqual(actions,[]);
  const replies=await Promise.all(Array.from({length:4},async()=> (await call('/start','POST')).json()));
  assert.ok(replies.every(r=>['starting','running'].includes(r.state)));
  assert.deepEqual(actions,['start']);
  const until=async pred=>{for(let i=0;i<60 && !pred();i++)await delay(500);assert.ok(pred())};
  await until(()=>restoreRequests.length===1);
  assert.match(restoreRequests[0],/^lease-\d+$/);
  assert.equal((await (await call('/stop','POST')).json()).state,'stopping');
  await until(()=>actions.includes('stop'));
  async function checkFinal(){
    const res=await (await call('/status')).json();
    if(res.state==='stopped')assert.equal(res.startEnabled,false);
    return res.state==='stopped';
  }
  for(let i=0;i<45;i++){if(await checkFinal())return;await delay(500)}
  assert.fail('lease did not reconcile');
});

test('deadline alarm calls the fixed provider stop when no browser stays connected',async t=>{
  const {mf,call,actions}=fixtures({shortDeadline:true});t.after(()=>mf.dispose());
  assert.equal((await (await call('/start','POST')).json()).state,'starting');
  for(let i=0;i<50 && actions.length<2;i++)await delay(500);
  assert.deepEqual(actions,['start','stop']);
});
