export const cap = (value,low,high) => Math.max(low, Math.min(high,value));
export const SEA = 0.16;
export const ROAD = 19;
export const RAIL = 27;
const dist = (a,b) => Math.hypot(a.x-b.x,a.z-b.z);
export function sand(x,z) {
  if (z < -32) return .23 - Math.min(10,(-32-z)*.07 + Math.max(0,-40-z)*.12);
  const y = -z;
  const ridge = .22 + 5.9/(1+Math.exp((y-10)/3.3)) + .6*Math.sin(x*.21)*Math.sin(y*.17)*Math.exp(-(((y-4)/18)**2));
  if (Math.abs(x)<3.15 && y>-4.5 && y<18.5) return Math.min(ridge,6.20-(y+4)*.26-.18);
  return ridge;
}
export function floor(x,z) {
  if(Math.abs(x)<2.87 && z<=10.1 && z>=4) return 6.34;
  if(Math.abs(x)<2.87 && z<4 && z>-18) return Math.max(sand(x,z),6.30-Math.floor((4-z)/.61)*.159);
  if(Math.abs(z-ROAD)<3.35) return roadY(x);
  if(Math.abs(z-RAIL)<2.6) return railY(x);
  return sand(x,z);
}
export const roadY = x => Math.max(sand(x,ROAD),sand(x,ROAD+3),sand(x,ROAD-3))+.12;
export const railY = x => Math.max(sand(x,RAIL-2),sand(x,RAIL+2))+.22;
export function trainAt(t) {
  // A local shuttle brakes to a stop beside the station for ten seconds each way.
  const u=(t+10)%100,reverse=u>=50,step=u%50;
  const travel=step<10 ? 0 : (1-Math.cos((step-10)/40*Math.PI))/2;
  return {x:reverse?85-82*travel:3+82*travel,z:RAIL,yaw:reverse?-Math.PI/2:Math.PI/2,stopped:step<10};
}
export function createWorld() {
 return {x:10,z:16,y:0,yaw:-.72,pitch:.21,mode:'walk',diving:false,depth:0,time:-10,
   mechanic:{x:1.65,z:7.4,loaded:false},car:{x:8,z:ROAD,yaw:Math.PI/2,speed:0},drone:{x:-5,z:8,y:9,energy:3,active:false,cooldown:0,anchorX:-5,anchorZ:8},
   shots:[],cooldown:0,shield:3,wins:0,hits:0,notice:'',noticeTime:0};
}
function tell(s,text){s.notice=text;s.noticeTime=3;}
export function nearby(s) {
 const t=trainAt(s.time);
 if(s.mode==='drive'||s.mode==='train')return 'exit';
 const dc=dist(s,s.car),dt=dist(s,t);
 if(t.stopped && dt<=6 && dt<dc) return 'train';
 if(dc<=5.6) return 'car';
 if(s.mechanic.loaded && s.mode==='walk' && dist(s,s.mechanic)<2.6) return 'mechanic';
 if(dist(s,s.drone)<12 && s.mode==='walk') return 'drone';
 return '';
}
export function interact(s,ready={car:true,train:true}) {
 switch(nearby(s)){
 case 'exit': {
  if(s.mode==='drive' && Math.abs(s.car.speed)>2){tell(s,'Brake before stepping out');break;}
  if(s.mode==='train' && !trainAt(s.time).stopped){tell(s,'Wait for the station');break;}
  s.z-=3.3;s.mode='walk';s.diving=false;break;
 }
 case 'car': if(ready.car){s.mode='drive';s.car.speed=0;s.yaw=s.car.yaw;s.pitch=0;}else tell(s,'Car model is loading');break;
 case 'train':if(ready.train){s.mode='train';s.yaw=-Math.PI/2;s.pitch=0;}else tell(s,'Train model is loading');break;
 case 'mechanic':tell(s,'Mechanic: The solar train stops at both ends of the line.');break;
 case 'drone':s.drone.active=!s.drone.active;s.drone.energy=3;s.shield=3;s.shots=[];s.drone.cooldown=2;tell(s,s.drone.active?'Resonance trial started':'Trial paused');break;
 default: tell(s,'Move closer to a vehicle or the drone');
 }
}
export function dive(s){if(s.mode==='swim'){s.diving=!s.diving;}else tell(s,'Enter deeper water to dive');}
export function pulse(s){
 if(s.mode==='drive'||s.mode==='train'||s.cooldown>0)return;
 if(!s.drone.active){tell(s,'Approach the drone and start the trial');return;}
 s.cooldown=.32;
 const ox=s.x,oy=s.y,oz=s.z, vx=Math.sin(s.yaw)*Math.cos(s.pitch),vy=Math.sin(s.pitch),vz=-Math.cos(s.yaw)*Math.cos(s.pitch);
 const dx=s.drone.x-ox,dy=s.drone.y-oy,dz=s.drone.z-oz,length=Math.hypot(dx,dy,dz)||1;
 const assist=(dx*vx+dy*vy+dz*vz)/length>.93;
 s.shots.push({x:ox,y:oy,z:oz,vx:assist?dx/length:vx,vy:assist?dy/length:vy,vz:assist?dz/length:vz,enemy:false,ttl:1.8});
}
function moveCar(s,i,dt){
 const car=s.car;
 const gas=i.gas || Math.max(0,i.forward),brake=i.brake || Math.max(0,-i.forward);
 const accel=gas*7-(car.speed>0.1?13:3)*brake;
 car.speed=cap(car.speed+accel*dt,-4.5,24)*Math.exp(-dt*((gas || brake) ? .12 : .45));
 car.yaw+=i.side*cap(Math.abs(car.speed)*.23,0,1.3)*Math.sign(car.speed)*dt;
 const nx=cap(car.x+Math.sin(car.yaw)*car.speed*dt,-100,100),nz=car.z-Math.cos(car.yaw)*car.speed*dt;
 const low=ROAD-4.6,high=ROAD+4.6;
 if(nz<low||nz>high||Math.abs(nx)>=99.99){car.speed*=Math.exp(-dt*10);}
 car.x=nx;car.z=cap(nz,low,high);s.x=car.x;s.z=car.z;s.y=roadY(s.x)+1.3;s.yaw=car.yaw;
}
function walk(s,i,dt){
 const speed=s.mode==='swim'?3.0:(i.sprint?7.8:4.4);
 const dx=(Math.sin(s.yaw)*i.forward+Math.cos(s.yaw)*i.side)*speed*dt;
 const dz=(-Math.cos(s.yaw)*i.forward+Math.sin(s.yaw)*i.side)*speed*dt;
 const allowed=(x,z)=> Math.hypot(x+13,z-2)>2.78 && !(x>7.65 && x<16.35 && z< -20.35 && z> -29.7);
 if(allowed(s.x+dx,s.z))s.x=cap(s.x+dx,-98,98);
 if(allowed(s.x,s.z+dz))s.z=cap(s.z+dz,-95,29);
 const bottom=floor(s.x,s.z),waterDepth=SEA-bottom;
 s.mode=waterDepth>(s.mode==='swim'?.68:.86)?'swim':'walk';
 if(s.mode==='swim'){
  if(i.rise)s.diving=false;
  const target=s.diving?cap(waterDepth-.36,0,4.2):0;
  s.depth+=(target-s.depth)*(1-Math.exp(-dt*2.2));
  s.y=SEA+.24-s.depth+Math.sin(s.time*2.8)*.06;
 }else{s.diving=false;s.depth=0;s.y=bottom+1.62;}
}
function moveProjectiles(s,dt){
 const d=s.drone;
 d.x=d.anchorX+Math.sin(s.time*.55)*1.45;d.z=d.anchorZ+Math.sin(s.time*.39)*1.03;d.y=floor(d.x,d.z)+2.35+Math.sin(s.time*1.45)*.34;
 if(!d.active)return;
 d.cooldown-=dt;
 if(d.cooldown<=0 && dist(s,d)<24){
  const dx=s.x-d.x,dy=s.y-d.y,dz=s.z-d.z,len=Math.hypot(dx,dy,dz)||1;
  s.shots.push({x:d.x,y:d.y,z:d.z,vx:dx/len,vy:dy/len,vz:dz/len,enemy:true,ttl:4});d.cooldown=3.1;
 }
 for(const p of s.shots){
  const v=p.enemy?5.2:22;p.x+=p.vx*v*dt;p.y+=p.vy*v*dt;p.z+=p.vz*v*dt;p.ttl-=dt;
  const target=p.enemy?s:d;
  if(Math.hypot(p.x-target.x,p.y-target.y,p.z-target.z)<(p.enemy?.58:.93)){
   p.ttl=0;
   if(p.enemy){s.shield-=1;} else {d.energy-=1;s.hits++;}
  }
 }
 s.shots=s.shots.filter(p=>p.ttl>0);
 if(d.energy<=0 || s.shield<=0){if(d.energy<=0)s.wins++;tell(s,d.energy<=0?'Resonance trial complete':'Shield depleted · trial ended');d.active=false;s.shots=[];}
}
export function step(s,i,dt){
 dt=cap(dt,0,.05);s.time+=dt;s.cooldown=Math.max(0,s.cooldown-dt);s.noticeTime-=dt;
 if(s.mode!=='drive'){s.yaw+=i.lookX*dt*1.9;s.pitch=cap(s.pitch+i.lookY*dt*1.25,-1.3,1.15);}
 if(s.mode==='drive')moveCar(s,i,dt);
 else if(s.mode==='train'){const t=trainAt(s.time);s.x=t.x;s.z=t.z;s.y=railY(t.x)+2.4;}
 else walk(s,i,dt);
 moveProjectiles(s,dt);
}
