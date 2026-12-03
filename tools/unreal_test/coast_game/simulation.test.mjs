import test from 'node:test';
import assert from 'node:assert/strict';
import {createWorld,step,nearby,interact,pulse,dive,trainAt,floor,roadY} from '../../../public/test-unreal-worldifact/coast-game/simulation.mjs';
const idle={forward:0,side:0,lookX:0,lookY:0,gas:0,brake:0};
function advance(s,seconds,input={}){for(let n=0;n<Math.round(seconds*60);n++)step(s,{...idle,...input},1/60);}
test('Coast steps lead through shallow water to swimming, dive and return',()=>{
 const s=createWorld();s.x=0;s.z=4;s.yaw=0;const top=floor(0,4);advance(s,4,{forward:1});assert.ok(floor(s.x,s.z)<top-3);advance(s,11,{forward:1});assert.equal(s.mode,'swim');dive(s);advance(s,2);assert.ok(s.y<-.75);assert.ok(s.y>floor(s.x,s.z));advance(s,3,{rise:1});assert.ok(s.y>.1);s.yaw=Math.PI;advance(s,10,{forward:1});assert.equal(s.mode,'walk');assert.equal(s.diving,false);
});
test('Pilot can enter the loaded car, steer, brake and exit on foot',()=>{
 const s=createWorld();assert.equal(nearby(s),'car');interact(s,{car:false,train:true});assert.equal(s.mode,'walk');interact(s);assert.equal(s.mode,'drive');advance(s,3,{gas:1});assert.ok(s.x>20 && s.car.speed>8);interact(s);assert.equal(s.mode,'drive');advance(s,.3,{gas:.6,side:1});assert.notEqual(s.car.yaw,Math.PI/2);for(let n=0;n<180&&s.car.speed>1;n++)step(s,{...idle,brake:1},1/60);interact(s);assert.equal(s.mode,'walk');assert.ok(Number.isFinite(roadY(s.x)));
});
test('Shuttle stops at each terminus; rides follow the train, exits require a stop',()=>{
 const s=createWorld();s.x=3;s.z=24;assert.equal(nearby(s),'train');interact(s);assert.equal(s.mode,'train');advance(s,19);assert.ok(s.x>10);interact(s);assert.equal(s.mode,'train');advance(s,33);assert.ok(trainAt(s.time).stopped);interact(s);assert.equal(s.mode,'walk');assert.equal(s.diving,false);
});
test('Energy pulses travel through the arena and both players can lose shield',()=>{
 const s=createWorld();s.x=-4;s.z=12;advance(s,.1);assert.equal(nearby(s),'drone');interact(s);assert.ok(s.drone.active);
 for(let index=0;index<3;index++){const d=s.drone;const dx=d.x-s.x,dy=d.y-s.y,dz=d.z-s.z;s.yaw=Math.atan2(dx,-dz);s.pitch=Math.atan2(dy,Math.hypot(dx,dz));pulse(s);advance(s,.55);}
 assert.equal(s.wins,1);assert.equal(s.drone.active,false);interact(s);advance(s,12);assert.equal(s.shield,0);assert.equal(s.drone.active,false);
});
test('Walking collision protects the lighthouse and pavilion footprints',()=>{const s=createWorld();s.x=-13;s.z=6;s.yaw=0;advance(s,3,{forward:1});assert.ok(s.z>=4.77);s.x=11;s.z=-18;advance(s,3,{forward:1});assert.ok(s.z>=-20.36);});

test('the optional full-resolution harbour mechanic responds only after loading',()=>{
 const state=createWorld();state.x=state.mechanic.x;state.z=state.mechanic.z;
 assert.notEqual(nearby(state),'mechanic');
 state.mechanic.loaded=true;assert.equal(nearby(state),'mechanic');
 interact(state);assert.match(state.notice,/solar train/);
});
