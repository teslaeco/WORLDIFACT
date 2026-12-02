import test from 'node:test';
import assert from 'node:assert/strict';
import {FixedStepClock,FIXED_SECONDS,MAX_FRAME_GAP_SECONDS,startLanding,restartFlight,stepFlight,groundContact,segmentDistance} from './flight-core.mjs';

const flat=()=>0;
const state=overrides=>({phase:6,day:1,x:0,z:-54,y:30,heading:Math.PI,speed:17,bank:0,time:0,flight:0,
  throttle:.65,gate:0,score:0,landings:0,distance:0,paused:false,peak:0,ready:true,...overrides});
const controls={turn:.2,climb:.1,throttleDelta:.05};
const advance=(s,dt=FIXED_SECONDS,input=controls,terrainHeight=flat,gates=[])=>stepFlight(s,input,dt,{terrainHeight,gates});
const close=(actual,expected,tolerance=1e-8)=>assert.ok(Math.abs(actual-expected)<tolerance,`${actual} != ${expected}`);

function renderSchedule(fps,seconds){
  const s=state(),clock=new FixedStepClock();let steps=0;
  clock.advance(0,true,()=>assert.fail('first sample must establish a clock'));
  for(let i=1;i<=fps*seconds;i++)steps+=clock.advance(i*1000/fps,true,dt=>advance(s,dt)).steps;
  return {s,steps};
}

test('equal wall time at 2, 10, 15, 30, 60 and 144 FPS produces identical flight and throttle',()=>{
  const expected=renderSchedule(60,12);
  assert.equal(expected.steps,1440);
  for(const fps of [2,10,15,30,144]){
    const observed=renderSchedule(fps,12);assert.equal(observed.steps,expected.steps);
    for(const key of ['x','z','y','heading','speed','bank','time','flight','throttle','distance'])close(observed.s[key],expected.s[key]);
  }
});

test('variable frame durations preserve all ordinary frame time without a growing backlog',()=>{
  const s=state(),clock=new FixedStepClock();clock.advance(0,true,()=>{});let now=0,ticks=0;
  for(const ms of [100,4,50,12,300,17,100,417]){now+=ms;ticks+=clock.advance(now,true,dt=>advance(s,dt)).steps;}
  assert.equal(ticks,120);close(s.flight,1);assert.ok(clock.accumulator<FIXED_SECONDS);
});

test('pause drops accumulated fractions and a five-minute resume frame never catches up',()=>{
  const clock=new FixedStepClock(),s=state();clock.advance(0,true,()=>{});
  clock.advance(4,true,dt=>advance(s,dt));clock.advance(5,false,dt=>advance(s,dt));
  clock.advance(300005,false,dt=>advance(s,dt));
  assert.equal(clock.advance(300105,true,dt=>advance(s,dt)).steps,0);close(s.flight,0);
  clock.advance(300105+1000/120,true,dt=>advance(s,dt));close(s.flight,FIXED_SECONDS);
});

test('unexpected long frame is reported as an interruption without moving the pilot',()=>{
  const clock=new FixedStepClock(),s=state();clock.advance(0,true,()=>{});const before=structuredClone(s);
  const result=clock.advance((MAX_FRAME_GAP_SECONDS+1)*1000,true,dt=>advance(s,dt));
  assert.equal(result.interrupted,true);assert.equal(result.steps,0);assert.deepEqual(s,before);
  assert.equal(clock.advance(2000,true,dt=>advance(s,dt)).steps,0);
});

test('negative/non-finite clock samples cannot move simulation backward or contaminate state',()=>{
  const clock=new FixedStepClock();clock.advance(100,true,()=>{});
  assert.equal(clock.advance(90,true,()=>assert.fail()).interrupted,true);
  assert.equal(clock.advance(NaN,true,()=>assert.fail()).interrupted,true);
});

test('paused and not-ready states remain unchanged even if called directly',()=>{
  for(const override of [{paused:true},{ready:false}]){
    const s=state(override),before=structuredClone(s);assert.deepEqual(advance(s),[]);assert.deepEqual(s,before);
  }
});

test('free flight maintains world altitude over rising terrain instead of following the slope',()=>{
  const terrain=x=>x*.5,s=state({x:0,z:0,y:50,heading:Math.PI/2,flight:6,time:0});
  const initialWorldY=terrain(s.x)+s.y;
  advance(s,FIXED_SECONDS,{turn:0,climb:0,throttleDelta:0},terrain);
  const expectedWorldY=initialWorldY+.25*Math.sin(FIXED_SECONDS*.35)*FIXED_SECONDS;
  close(terrain(s.x)+s.y,expectedWorldY);assert.ok(s.y<50);
});

test('crossing a valley at the climb ceiling does not snap world altitude downward',()=>{
  const terrain=x=>-x*10,s=state({x:0,z:0,y:230,heading:Math.PI/2,flight:6,time:0});
  advance(s,FIXED_SECONDS,{turn:0,climb:1,throttleDelta:0},terrain);
  close(terrain(s.x)+s.y,230);assert.ok(s.y>230);
  const before=terrain(s.x)+s.y;advance(s,FIXED_SECONDS,{turn:0,climb:-1,throttleDelta:0},terrain);
  assert.ok(terrain(s.x)+s.y<before);
});

test('ground impact ends a flight without tunnelling through terrain or awarding a landing',()=>{
  const terrain=x=>Math.max(0,x)*100,s=state({x:0,z:0,y:.5,heading:Math.PI/2,flight:6});
  const events=advance(s,FIXED_SECONDS,{turn:0,climb:0,throttleDelta:0},terrain);
  assert.equal(events.at(-1).type,'terrain-contact');assert.equal(s.phase,8);assert.equal(s.y,0);
  assert.ok(s.x<.01);assert.equal(s.landings,0);assert.equal(s.score,0);assert.equal(s.speed,0);
});

test('swept heightfield sampling catches a ridge between clear endpoints',()=>{
  const ridge=x=>Math.max(0,2-8*Math.abs(x-.5));
  const hit=groundContact({x:0,y:1,z:0},{x:1,y:1,z:0},ridge);
  assert.ok(hit);close(hit.x,.375,1e-6);assert.equal(hit.z,0);
});

test('gate collision uses the gate world altitude and the travelled segment',()=>{
  const terrain=x=>x>0?40:0;
  const wrongAltitude=state({x:-.01,z:0,y:20,heading:0,flight:6});
  advance(wrongAltitude,FIXED_SECONDS,{turn:0,climb:0,throttleDelta:0},terrain,[[.01,0,20]]);
  assert.equal(wrongAltitude.gate,0);assert.equal(wrongAltitude.score,0);
  const correct=state({x:-.01,z:0,y:60,heading:0,flight:6});
  const events=advance(correct,FIXED_SECONDS,{turn:0,climb:0,throttleDelta:0},terrain,[[.01,0,20]]);
  assert.equal(correct.gate,1);assert.equal(correct.score,100);assert.equal(events[0].type,'gate');
  close(segmentDistance([0,5,0],[-20,5,0],[20,5,0]),0);
});

test('landing preconditions reject loading, pause, too-early flight and repeated requests',()=>{
  for(const override of [{ready:false,flight:5},{paused:true,flight:5},{flight:2},{phase:8,flight:5}]){
    const s=state(override),before=structuredClone(s);assert.equal(startLanding(s),false);assert.deepEqual(s,before);
  }
  const s=state({flight:5});assert.equal(startLanding(s),true);assert.equal(s.phase,7);
  const before=structuredClone(s);assert.equal(startLanding(s),false);assert.deepEqual(s,before);
});

test('assisted landing finishes exactly once, stays finite at a vertical approach and counts flight time',()=>{
  const s=state({x:0,z:-54,heading:1.2,flight:6});assert.equal(startLanding(s),true);
  let landEvents=0;for(let i=0;i<1800;i++)landEvents+=advance(s).filter(event=>event.type==='landed').length;
  assert.equal(landEvents,1);assert.equal(s.phase,8);assert.equal(s.landings,1);assert.equal(s.score,150);
  assert.equal(s.y,0);assert.equal(s.speed,0);close(s.heading,1.2);assert.ok(s.flight>=19&&s.flight<19.02);
  const stopped={x:s.x,y:s.y,z:s.z,flight:s.flight,distance:s.distance};advance(s);
  assert.deepEqual({x:s.x,y:s.y,z:s.z,flight:s.flight,distance:s.distance},stopped);
});

test('restart resets transient flight state, preserves accumulated results and cannot interrupt flight',()=>{
  const s=state({phase:8,score:150,landings:1,flight:25,bank:.2,finishReason:'landed',landing:{elapsed:8}});
  assert.equal(restartFlight(s),true);assert.equal(s.phase,6);assert.equal(s.flight,0);assert.equal(s.landing,null);
  assert.equal(s.finishReason,null);assert.equal(s.throttle,.65);assert.equal(s.score,150);assert.equal(s.landings,1);
  const before=structuredClone(s);assert.equal(restartFlight(s),false);assert.deepEqual(s,before);
});
