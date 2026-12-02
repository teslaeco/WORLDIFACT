/* Static/VM policy checks, not a real extension or browser capability test. */
'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const root=process.env.WORLDIFACT_EXTENSION_ROOT || [path.resolve(__dirname,'../extension'),path.resolve(__dirname,'../extension')].find(candidate=>fs.existsSync(path.join(candidate,'manifest.json')));
const manifest=JSON.parse(fs.readFileSync(path.join(root,'manifest.json'),'utf8'));
const worker=fs.readFileSync(path.join(root,'service-worker.js'),'utf8');
const {KeyState,PadGesture}=require(path.join(root,'key-state.js'));
function workerFixture({result=[{result:{enabled:true}}],failure=false}={}) {
  let handler; const calls=[];
  const chrome={action:{onClicked:{addListener(callback){handler=callback;}},async setBadgeText(args){calls.push(['badge',args]);},async setTitle(args){calls.push(['title',args]);}},scripting:{async executeScript(args){calls.push(['inject',args]);if(failure)throw Error('SECRET_MUST_NOT_BE_REPORTED');return result;}}};
  vm.runInNewContext(worker,{chrome,Number});
  return {calls,run:tab=>handler(tab)};
}
test('manifest grants exactly activeTab and scripting with no broad extension capabilities',()=>{
  assert.equal(manifest.manifest_version,3);
  assert.deepEqual([...manifest.permissions].sort(),['activeTab','scripting']);
  for(const key of ['host_permissions','optional_host_permissions','optional_permissions','content_scripts','externally_connectable','web_accessible_resources','oauth2','chrome_url_overrides'])assert.equal(manifest[key],undefined,key);
  assert.equal(manifest.content_security_policy.extension_pages,"script-src 'self'; object-src 'none'");
});
test('action gesture injects only ordered local scripts into isolated main frame',async()=>{
  const f=workerFixture(); await f.run({id:42,url:'https://example.test/private'});
  const args=f.calls.find(c=>c[0]==='inject')[1];
  assert.equal(args.target.tabId,42);assert.equal(JSON.stringify(args.target.frameIds),'[0]');assert.equal(args.target.allFrames,undefined);assert.equal(args.world,'ISOLATED');
  assert.equal(JSON.stringify(args.files),'["editing.js","key-state.js","control.js"]');
  assert.ok(!JSON.stringify(f.calls).includes('example.test'));
});
test('missing tab id performs no injection or transport',async()=>{
  const f=workerFixture();await f.run({url:'https://example.test'});assert.equal(f.calls.length,0);
});
test('restricted-page failure reports fixed metadata without raw exception or URL',async()=>{
  const f=workerFixture({failure:true});await f.run({id:42,url:'https://example.test/private'});
  assert.ok(f.calls.some(c=>c[0]==='badge'&&c[1].text==='!'));
  assert.ok(!JSON.stringify(f.calls).includes('SECRET_MUST_NOT_BE_REPORTED'));
  assert.ok(!JSON.stringify(f.calls).includes('example.test'));
});
test('Shift and Caps use XOR for Polish letters and Shift is consumed',()=>{
  const s=new KeyState();assert.equal(s.character('ą'),'ą');s.toggleCaps();assert.equal(s.character('ą'),'Ą');s.toggleShift();assert.equal(s.character('ą'),'ą');assert.equal(s.character('1','!'),'!');s.consume();assert.equal(s.character('ą'),'Ą');assert.equal(s.character('1','!'),'1');
});
test('touchpad tap threshold, pointer identity and movement cannot cross-contaminate',()=>{
  const g=new PadGesture();assert.equal(g.begin(1,0,0,0),true);assert.equal(g.move(2,100,100),null);assert.equal(g.end(2,30),false);assert.equal(g.end(1,100),true);
  assert.equal(g.begin(1,0,0,0),true);assert.deepEqual(g.move(1,20,0),{x:20,y:0});assert.equal(g.end(1,100),false);
  assert.equal(g.begin(1,0,0,0),true);assert.equal(g.begin(2,0,0,0),false);assert.equal(g.end(1,100),false);assert.equal(g.end(2,100),false);
});
test('touchpad cancellation releases stale pointer state',()=>{
  const g=new PadGesture();g.begin(1,0,0,0);g.cancel();assert.equal(g.end(1,100),false);assert.equal(g.begin(2,0,0,0),true);assert.equal(g.end(2,100),true);
});
