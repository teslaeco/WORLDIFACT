import test from 'node:test';
import assert from 'node:assert/strict';
import {match,tick,rival} from './duel.mjs';
function steps(s,a,b,count){for(let i=0;i<count;i++)tick(s,a,b,1/60);}
test('a timed close combo requires distinct button presses and a reachable opponent',()=>{
 const s=match(); tick(s,{touch:true},{},.01);assert.equal(s.fighters[1].shield,100);
 s.fighters[0].x=-.7;s.fighters[1].x=.7;
 for(let n=0;n<3;n++){steps(s,{}, {},24);s.fighters[0].x=-.7;s.fighters[1].x=.7;tick(s,{touch:true},{},.01);}
 assert.equal(s.fighters[0].hits,3); assert.equal(s.fighters[1].shield,68);
});
test('guard uses charge and reduces incoming pulse damage',()=>{
 const s=match();steps(s,{}, {guard:true},2);tick(s,{pulse:true},{guard:true},.02);steps(s,{}, {guard:true},35);
 assert.equal(s.fighters[1].shield,99);assert.ok(s.fighters[1].charge<60);
});
test('lift, horizontal bounds and dash evade',()=>{
 const s=match();steps(s,{lift:1,move:-1}, {},300); assert.equal(s.fighters[0].y,5.5);assert.equal(s.fighters[0].x,-11.5);
 tick(s,{move:1,dash:true},{},.016); assert.ok(s.fighters[0].dash>0);assert.ok(s.fighters[0].charge<100);
});
test('rival closes distance and ends a round; restart resets shields',()=>{
 const s=match();for(let i=0;i<5500 && !s.winner;i++)tick(s,{},rival(s,1/60),1/60);
 assert.equal(s.winner,'right'); let frozen=s.clock; tick(s,{pulse:true},{},.02); assert.equal(s.clock,frozen);assert.equal(match().fighters[0].shield,100);
});
