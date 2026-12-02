/* Independent offline contract tests; these are not installed-extension/browser tests. */
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const modulePath = process.env.WORLDIFACT_EDITING_MODULE || [path.resolve(__dirname, '../extension/editing.js'),path.resolve(__dirname, '../extension/editing.js')].find(candidate=>fs.existsSync(candidate));
const api = require(modulePath);

class FakeInputEvent {
  constructor(type, options) { this.type = type; Object.assign(this, options); this.defaultPrevented = false; }
  preventDefault() { if (this.cancelable) this.defaultPrevented = true; }
}
function field({value='abc', start=0, end=start, type='text', tagName='INPUT', secret=false, maxLength=-1, autocomplete=''}={}) {
  let contents = value, reads = 0;
  const events = [], nativeCalls = [], listeners = new Map();
  const doc = {activeElement:null, defaultView:{InputEvent:FakeInputEvent}, execCommand(command) {
    nativeCalls.push({command, focused:doc.activeElement === target}); return false;
  }};
  const target = {type, tagName, isConnected:true, disabled:false, readOnly:false, maxLength,
    selectionStart:start, selectionEnd:end, selectionDirection:'none', ownerDocument:doc,
    getAttribute(name) { return name === 'autocomplete' ? autocomplete : null; }, hasAttribute(){return false;},
    focus() { doc.activeElement = target; },
    setSelectionRange(a,b,d='none') { this.selectionStart=Math.max(0,Math.min(contents.length,a)); this.selectionEnd=Math.max(this.selectionStart,Math.min(contents.length,b)); this.selectionDirection=d; },
    setRangeText(replacement,a,b,selectionMode) { contents=contents.slice(0,a)+replacement+contents.slice(b); this.setSelectionRange(a+replacement.length,a+replacement.length); },
    dispatchEvent(event) { events.push(event); for(const callback of listeners.get(event.type)||[]) callback(event); return !event.defaultPrevented; },
    on(name,callback) { listeners.set(name,[...(listeners.get(name)||[]),callback]); }
  };
  Object.defineProperty(target,'value',{get(){ reads++; if(secret) throw new Error('SECRET_READ_FORBIDDEN'); return contents; },set(v){contents=v;}});
  return {target,doc,events,nativeCalls,contents:()=>contents,reads:()=>reads};
}

test('grapheme Backspace/Delete removes full emoji, combining mark and flag',()=>{
  for(const middle of ['😀','a\u0301','👩🏽‍🚀','🇵🇱']) {
    const text='X'+middle+'Y';
    assert.deepEqual(api.planEdit(text,1+middle.length,1+middle.length,'Backspace'),{start:1,end:1+middle.length,replacement:'',inputType:'deleteContentBackward'});
    assert.deepEqual(api.planEdit(text,1,1,'Delete'),{start:1,end:1+middle.length,replacement:'',inputType:'deleteContentForward'});
  }
});
test('selection extends backward and returns without splitting emoji',()=>{
  assert.deepEqual(api.planEdit('X😀Y',3,3,'ArrowLeft','',true),{start:1,end:3,direction:'backward'});
  assert.deepEqual(api.planEdit('X😀Y',1,3,'ArrowRight','',true,'backward'),{start:3,end:3,direction:'forward'});
});
test('Home and ArrowUp remain at beginning of empty first line',()=>{
  for(const key of ['Home','ArrowUp']) assert.equal(api.planEdit('\nx',0,0,key).start,0);
});
test('ordinary insertion replaces selected range and emits cancellable beforeinput',()=>{
  const f=field({value:'A😀B',start:1,end:3});
  assert.equal(api.applyKey(f.target,{key:'Insert',text:'ą'}).ok,true);
  assert.equal(f.contents(),'AąB'); assert.equal(f.target.selectionStart,2);
  assert.deepEqual(f.events.map(e=>[e.type,e.inputType,e.cancelable]),[['beforeinput','insertText',true],['input','insertText',false]]);
});
test('password insert and selected deletion never read value or expose event data',()=>{
  const f=field({value:'secret',type:'password',secret:true,start:2,end:4});
  assert.equal(api.applyKey(f.target,{key:'Insert',text:'X'}).ok,true);
  assert.equal(f.contents(),'seXet'); assert.equal(f.reads(),0);
  assert.ok(f.events.every(e=>e.data===null));
  f.target.setSelectionRange(1,3);
  assert.equal(api.applyKey(f.target,{key:'Backspace'}).ok,true);
  assert.equal(f.contents(),'set'); assert.equal(f.reads(),0);
});
test('one-time-code field receives password-level no-read handling',()=>{
  const f=field({value:'123456',secret:true,autocomplete:'one-time-code',start:6});
  assert.equal(api.applyKey(f.target,{key:'Insert',text:'7'}).ok,true); assert.equal(f.reads(),0);
  assert.ok(f.events.every(e=>e.data===null));
});
test('collapsed protected deletion focuses exact target then safely refuses unsupported native edit',()=>{
  const f=field({value:'secret',type:'password',secret:true,start:6}); f.doc.activeElement={};
  assert.equal(api.applyKey(f.target,{key:'Backspace'}).ok,false);
  assert.deepEqual(f.nativeCalls,[{command:'delete',focused:true}]); assert.equal(f.reads(),0); assert.equal(f.contents(),'secret');
});
test('protected Home/End clamps selection without reading secret',()=>{
  const f=field({value:'secret',type:'password',secret:true,start:3});
  assert.equal(api.applyKey(f.target,{key:'End'}).ok,true); assert.equal(f.target.selectionStart,6);
  assert.equal(api.applyKey(f.target,{key:'Home'}).ok,true); assert.equal(f.target.selectionStart,0); assert.equal(f.reads(),0);
});
test('cancelled beforeinput leaves contents and selection unchanged',()=>{
  const f=field({start:1,end:2}); f.target.on('beforeinput',e=>e.preventDefault());
  assert.equal(api.applyKey(f.target,{key:'Insert',text:'X'}).ok,false);
  assert.equal(f.contents(),'abc'); assert.equal(f.target.selectionStart,1); assert.equal(f.events.length,1);
});
test('page focus, readonly, type or connectivity mutation aborts edit',()=>{
  for(const mutate of [f=>f.doc.activeElement={},f=>f.target.readOnly=true,f=>f.target.type='password',f=>f.target.isConnected=false]) {
    const f=field({start:1}); f.target.on('beforeinput',()=>mutate(f));
    assert.equal(api.applyKey(f.target,{key:'Insert',text:'X'}).ok,false); assert.equal(f.contents(),'abc'); assert.equal(f.events.length,1);
  }
});
test('Enter never submits single-line fields; textarea receives newline',()=>{
  const f=field({start:1}); f.target.form={submit(){throw Error('must never submit');},requestSubmit(){throw Error('must never request submit');}};
  assert.equal(api.applyKey(f.target,{key:'Enter'}).ok,false); assert.equal(f.contents(),'abc'); assert.equal(f.events.length,0);
  const t=field({start:1,tagName:'TEXTAREA'}); assert.equal(api.applyKey(t.target,{key:'Enter'}).ok,true); assert.equal(t.contents(),'a\nbc');
});
test('email/number null selection does not overwrite contents via range fallback',()=>{
  for(const type of ['email','number']) {
    const f=field({value:'42',type,start:null,end:null});
    assert.equal(api.applyKey(f.target,{key:'Insert',text:'X'}).ok,false); assert.equal(f.contents(),'42');
  }
});
test('maxLength is enforced for setRangeText insertion without partial grapheme',()=>{
  const f=field({value:'abc',start:3,maxLength:4});
  assert.equal(api.applyKey(f.target,{key:'Insert',text:'😀'}).ok,false); assert.equal(f.contents(),'abc');
  assert.equal(api.applyKey(f.target,{key:'Insert',text:'x'}).ok,true); assert.equal(f.contents(),'abcx');
});
test('protected maxLength is enforced using native edit or honest refusal without reading secret',()=>{
  const f=field({value:'secret',type:'password',secret:true,start:6,maxLength:6});
  assert.equal(api.applyKey(f.target,{key:'Insert',text:'X'}).ok,false); assert.equal(f.contents(),'secret'); assert.equal(f.reads(),0);
});
test('ordinary beforeinput value replacement aborts the stale edit',()=>{
  const f=field({value:'abc',start:1}); f.target.on('beforeinput',()=>{f.target.value='XYZ';});
  assert.equal(api.applyKey(f.target,{key:'Insert',text:'!'}).ok,false); assert.equal(f.contents(),'XYZ'); assert.equal(f.events.length,1);
});
test('beforeinput reducing maxLength cannot bypass the new field constraint',()=>{
  for(const secret of [false,true]) {
    const f=field({value:'abc',start:3,type:secret?'password':'text',secret});
    f.target.on('beforeinput',()=>{f.target.maxLength=3;});
    assert.equal(api.applyKey(f.target,{key:'Insert',text:'X'}).ok,false); assert.equal(f.contents(),'abc');
    if(secret)assert.equal(f.reads(),0);
  }
});
test('maxlength allows replacement fitting the limit without truncating Unicode',()=>{
  const f=field({value:'abcd',start:1,end:3,maxLength:4});
  assert.equal(api.applyKey(f.target,{key:'Insert',text:'😀'}).ok,true); assert.equal(f.contents(),'a😀d');
});
test('throwing page methods return fixed refusal and never arbitrary exception text',()=>{
  for(const method of ['focus','setSelectionRange','setRangeText','dispatchEvent']) {
    const f=field({start:1});f.target[method]=()=>{throw Error('SYNTHETIC_PRIVATE_SENTINEL');};
    const result=api.applyKey(f.target,{key:'Insert',text:'X'});
    assert.equal(result.ok,false);assert.ok(!JSON.stringify(result).includes('SYNTHETIC_PRIVATE_SENTINEL'));
  }
});
test('native-only email edits never read value or use unsupported range APIs',()=>{
  const f=field({value:'made-up@example.test',type:'email',start:null,end:null,secret:true});
  f.target.setRangeText=()=>{throw Error('range fallback forbidden');};
  f.doc.execCommand=(command,showUI,text)=>{assert.equal(f.doc.activeElement,f.target);assert.equal(command,'insertText');assert.equal(showUI,false);assert.equal(text,'X');return true;};
  assert.deepEqual(api.applyKey(f.target,{key:'Insert',text:'X'}),{ok:true,kind:'native-edit',reason:undefined});assert.equal(f.reads(),0);
});
