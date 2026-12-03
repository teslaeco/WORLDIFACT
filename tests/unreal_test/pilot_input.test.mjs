import test from 'node:test';
import assert from 'node:assert/strict';
import { GamepadInput, radialStick, updateThrottle, mergeFlightInput } from '../../public/test-unreal-worldifact/pilot-flight/input.mjs';
const makePad = (index = 0) => ({ index, connected: true, mapping: 'standard', axes: [0,0,0,0], buttons: Array.from({length:17},()=>({pressed:false,value:0})) });
const press = (pad, i, down = true) => { pad.buttons[i] = {pressed:down,value:down?1:0}; };
test('radial dead zone rejects drift and rescales smoothly without diagonal overspeed',()=>{
  assert.deepEqual(radialStick(.08,.08), {x:0,y:0});
  assert.ok(Math.abs(radialStick(.575,0).x-.5)<1e-12);
  assert.ok(Math.abs(Math.hypot(...Object.values(radialStick(1,1)))-1)<1e-12);
  assert.deepEqual(radialStick(NaN,Infinity), {x:0,y:0});
});
test('standard axes, both sticks, triggers and dpad map to bounded controls',()=>{
  const pad=makePad(), driver=new GamepadInput(); pad.axes=[1,-1,.575,-.575]; press(pad,7);press(pad,15);
  const input=driver.sample([null,pad]); assert.equal(input.turn,1);assert.ok(input.climb>0);assert.ok(input.cameraX>0);assert.ok(input.cameraY>0);assert.equal(input.throttleDelta,1);
});
test('held buttons on connection cannot restart, land, pause or change camera',()=>{
  const pad=makePad(),driver=new GamepadInput();for(const i of [0,1,3,9])press(pad,i);
  assert.deepEqual(driver.sample([pad]).actions,[]);assert.deepEqual(driver.sample([pad]).actions,[]);
  for(const i of [0,1,3,9])press(pad,i,false);driver.sample([pad]);for(const i of [0,1,3,9])press(pad,i);
  assert.deepEqual(driver.sample([pad]).actions,['restart','land','camera','pause']);assert.deepEqual(driver.sample([pad]).actions,[]);
});
test('pause is sampled independently of flight simulation; reconnect and focus reset edges',()=>{
  const pad=makePad(),driver=new GamepadInput();driver.sample([pad]);press(pad,9);assert.deepEqual(driver.sample([pad]).actions,['pause']);
  assert.equal(driver.sample([pad],false).status,'inactive');assert.deepEqual(driver.sample([pad]).actions,[]);
  driver.sample([]);assert.deepEqual(driver.sample([pad]).actions,[]);
});
test('unknown mappings never assume standard button positions',()=>{
  const pad=makePad(),driver=new GamepadInput();pad.mapping='';pad.axes=[1,1];press(pad,1);
  const input=driver.sample([pad]);assert.equal(input.status,'unsupported-mapping');assert.equal(input.turn,0);assert.deepEqual(input.actions,[]);
});
test('controller switch does not inherit held actions and disconnected entries are ignored',()=>{
  const a=makePad(0),b=makePad(2),driver=new GamepadInput();driver.sample([a,b]);press(b,1);a.connected=false;
  const input=driver.sample([a,null,b]);assert.deepEqual(input.actions,[]);assert.equal(driver.index,2);
  assert.equal(driver.sample([a]).status,'disconnected');
});
test('throttle is time based, finite, bounded and limits stalled frame spikes',()=>{
  assert.equal(updateThrottle(.95,1,100),.985);assert.equal(updateThrottle(1,1,.1),1);assert.equal(updateThrottle(0,-1,.1),0);
  assert.equal(updateThrottle(.5,NaN,.1),.5);
  let t=.5;for(let i=0;i<60;i++)t=updateThrottle(t,1,1/60);assert.ok(Math.abs(t-.85)<1e-12);
});
test('keyboard and controller merge without exceeding physical input bounds',()=>{
  assert.deepEqual(mergeFlightInput({right:true,up:true},{turn:1,climb:1}),{turn:1,climb:1});
  assert.deepEqual(mergeFlightInput({left:true},{turn:1,climb:0}),{turn:0,climb:0});
});
