"use strict";
const {targets, places, regionalInfo} = require("./data/catalog.json");
const specs={
 niger:{id:'niger',w:630,h:720,p:30,l:-6,n:38,src:[-3.334,16.269],to:[10.31666667,33.71666667],river:257,display:'Niger',dest:'Gulf of Gabès',ex:105},
 nile:{id:'nile',w:560,h:720,p:80,l:27,n:33,src:[32.871,24.49],to:[28.98125,30.84375],river:80,display:'Nile',dest:'El Alamein',ex:80},
 world:{id:'world',w:1800,h:900,p:5,l:-180,n:90,display:'Earth',ex:32}
};
const rad=Math.PI/180, cos=Math.cos, sin=Math.sin, clip=(x,l,h)=>Math.max(l,Math.min(x,h)), NO=-32768;
function cell(G,x,y){if(!Number.isFinite(x)||!Number.isFinite(y))return -1;let u=Math.floor((x-G.l)*G.p),v=Math.floor((G.n-y)*G.p);return u<0||v<0||u>=G.w||v>=G.h?-1:v*G.w+u}
function ll(G,i){return [G.l+(i%G.w+.5)/G.p,G.n-(Math.floor(i/G.w)+.5)/G.p]}
function dist(a,b){let y=(b[1]-a[1])*rad/2,x=(b[0]-a[0])*rad/2;return 12742.0176*Math.asin(Math.min(1,Math.sqrt(sin(y)**2+cos(a[1]*rad)*cos(b[1]*rad)*sin(x)**2)))}
function grid(k,bytes){
 const G={...specs[k]},N=G.w*G.h;
 if(bytes.byteLength!==N*2+Math.ceil(N/8))throw Error('Incomplete elevation grid');
 G.Z=new Int16Array(bytes,0,N);G.veg=new Uint8Array(bytes,N*2);return G
}
function green(G,i){return G.veg[i>>3]>>(i&7)&1}
// Activate passable cells in increasing order of ridge height. Reachability
// uses the very same edges and diagonal corner rule as the shortest path.
function lowestPass(G,a,b){
 const {w,h,Z,mask}=G, km=111.195/G.p;
 const east=Float64Array.from({length:h},(_,y)=>km*cos(rad*(G.n-(y+.5)/G.p))),diag=Float64Array.from(east,x=>Math.hypot(km,x));
 const seen=new Uint8Array(Z.length),next=new Int32Array(Z.length),head=new Int32Array(501).fill(-1);
 const add=(i,z)=>{seen[i]=1;next[i]=head[z];head[z]=i};
 for(let level=Math.max(0,Z[a]);level<=500;level++){
  if(!seen[a])add(a,level);
  while(head[level]!==-1){
   const i=head[level];head[level]=next[i];
   if(i===b)return level;
   const x=i%w,y=i/w|0;
   for(let v=-1;v<=1;v++)for(let u=-1;u<=1;u++){
    const j=i+v*w+u;
    if(!mask[j]||seen[j]||x+u<0||x+u>=w)continue;
    if(u&&v&&(!mask[i+u]||!mask[i+v*w]))continue;
    const edge=u?(v?(diag[y]+diag[y+v])/2:east[y]):km;
    if(Math.abs(Z[i]-Z[j])<=9.99*edge)add(j,Math.max(level,Z[j]));
   }
  }
 }
 throw Error('No low desert corridor connects these points. Try another reach or outlet.');
}
function route(G,A,B,strategy='valley'){
 if(A<0||B<0||G.Z[A]===NO||G.Z[B]===NO||A===B)throw Error('Choose two different land cells.');
 if(!G.mask?.[A]||!G.mask[B])throw Error('Both points must be in a low-relief desert corridor.');
 const {w,h,p,n,Z,mask}=G,N=w*h,km=111.195/p,xx=B%w,yy=B/w|0;
 const key=A+'|'+B;
 if(!G.passCache||G.passCache.size>20)G.passCache=new Map();
 if(!G.passCache.has(key))G.passCache.set(key,lowestPass(G,A,B));
 const cap=G.passCache.get(key);
 const d=new Float64Array(N).fill(Infinity),prev=new Int32Array(N).fill(-1),q=new Int32Array(N+1),ix=new Int32Array(N),f=new Float64Array(N);
 const east=Float64Array.from({length:h},(_,y)=>km*cos(rad*(n-(y+.5)/p))),diag=Float64Array.from(east,x=>Math.hypot(km,x)),minE=Math.min(east[0],east[h-1]);
 let len=0;d[A]=0;q[++len]=A;ix[A]=1;
 // Every mode uses the same exclusions. Only the cost of permitted edges varies.
 const factor=strategy==='short'?4:strategy==='protect'?9:14,penalty=strategy==='protect'?12:1.6;
 while(len){
 let i=q[1],t=q[len--],k=1;
 if(i===B)break;
 ix[i]=-1;
 if(len){while(k*2<=len){let r=k*2;if(r<len&&f[q[r+1]]<f[q[r]])r++;if(f[t]<=f[q[r]])break;q[k]=q[r];ix[q[k]]=k;k=r}q[k]=t;ix[t]=k}
 const x=i%w,y=i/w|0;
 for(let v=-1;v<=1;v++)for(let u=-1;u<=1;u++){
 let j=i+v*w+u;
 if(ix[j]<0||j<0||j>=N||u+x<0||u+x>=w||!mask[j]||Z[j]>cap)continue;
 if(u&&v&&(!mask[i+u]||!mask[i+v*w]))continue;
 const lenKm=u?(v?(diag[y]+diag[y+v])/2:east[y]):km;
 const dz=Z[j]-Z[i],slope=Math.abs(dz)/lenKm;
 if(slope>9.99)continue;
 const local=((mask[j]&15)-1)*3,crest=Math.max(0,Z[j]-Z[A]),climb=Math.max(0,dz);
 const cost=d[i]+lenKm*(1+factor*((local/58)**2+(crest/400)**2+(slope/12)**2)+penalty*green(G,j))+factor*climb;
 if(cost>=d[j])continue;
 d[j]=cost;prev[j]=i;f[j]=cost+Math.sqrt(((x+u-xx)*minE)**2+((y+v-yy)*km)**2);
 let m=ix[j]||++len;
 while(m>1&&f[q[m>>1]]>f[j]){q[m]=q[m>>1];ix[q[m]]=m;m>>=1}q[m]=j;ix[j]=m;
 }}
 if(prev[B]<0)throw Error('No low desert corridor connects these points. Try a different river reach or coast.');
 let path=[];for(let i=B;i>=0;i=prev[i])path.push(i);return path.reverse()
}
function solve(G,A,B,strategy='valley',via=-1,useRiver=false){
 if(!(G.mask?.[A]&16))throw Error('Choose a mapped river in the desert lowlands for A.');
 if(!(G.mask[B]>=32))throw Error('B must touch a sea or ocean on a low desert coast.');
 if(via>=0&&!G.mask[via])throw Error('The waypoint lies outside the desert lowlands.');
 let path=via<0?route(G,A,B,strategy):route(G,A,via,strategy).concat(route(G,via,B,strategy).slice(1));
 if(new Set(path).size<path.length)throw Error('That waypoint would double back. Pick another point along the valley.');
 if(path.length<5)throw Error('Choose a longer river reach to fit three lake sites.');
 if(path.length>12000)throw Error('Select closer points.');
 const xy=path.map(i=>ll(G,i)),h=path.map(i=>G.Z[i]),s=[0];
 let high=0,low=0,up=0,raise=0,foot=0,block=-1,veg=0;
 for(let i=1;i<path.length;i++){
  const dk=dist(xy[i],xy[i-1]);s[i]=s[i-1]+dk;veg+=dk*green(G,path[i]);
  if(h[i]>h[high])high=i;if(h[i]<h[low])low=i;
  if(h[i]>h[i-1])up+=h[i]-h[i-1];
  if(h[i]-h[low]>raise){raise=h[i]-h[low];foot=low;block=i}
 }
 const [dx,dy]=[[0,0],[-1,0],[1,0],[0,1],[0,-1]][G.mask[B]>>5];
 const outlet=[xy.at(-1)[0]+dx/(2*G.p),xy.at(-1)[1]+dy/(2*G.p)];
 const shoreKm=dist(xy.at(-1),outlet);
 const maxSlope=Math.max(...h.slice(1).map((z,j)=>Math.abs(z-h[j])/(s[j+1]-s[j])))/10;
 if(maxSlope>1)throw Error('A step on this path is steeper than 1%. Choose a gentler valley.');
 return {path,xy,h,s,outlet,shoreKm,maxSlope,km:s[s.length-1],up,high,low,raise,foot,block,veg,net:Math.max(0,h[high]-h[0]),strategy};
}
// Minimum outlet height on an eight-neighbour grid. Outside pixels are open.
function fillSurface(G){
 if(G.fill)return G.fill;
 const {w,h,Z}=G,N=w*h,F=new Int16Array(N).fill(32767);
 // Buckets ordered by integer metres, avoiding a large min heap.
 const head=new Int32Array(40000).fill(-1),next=new Int32Array(N);
 const push=(i,z)=>{let b=z+20000;F[i]=z;next[i]=head[b];head[b]=i};
 for(let i=0;i<N;i++)if(i<w||i>=N-w||i%w===0||i%w===w-1||Z[i]===NO)push(i,Z[i]===NO?-15000:Z[i]);
 for(let b=0;b<head.length;b++)while(head[b]!==-1){
  let i=head[b];head[b]=next[i];let x=i%w,y=i/w|0;
  for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){
   let j=i+dy*w+dx;if(j<0||j>=N||x+dx<0||x+dx>=w||F[j]!==32767)continue;
   push(j,Math.max(Z[j],F[i]));
  }
 }
 return G.fill=F
}
function basin(G,t,depth){
 const points=[],a=t.basin.a,s=t.path[a],{w,h,Z,p}=G;
 if(!t.basin.depth||!depth)return {points,a,area:0,volume:0,depth:0};
 depth=Math.min(t.basin.depth,depth);
 const level=Z[s]+depth,seen=new Uint8Array(w*h),km=111.195/p;
 let area=0,volume=0;points.push(s);seen[s]=1;
 for(let r=0;r<points.length;r++){
  let i=points[r],x=i%w,cellArea=km**2*cos(rad*ll(G,i)[1]);area+=cellArea;volume+=(level-Z[i])*cellArea;
  for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){
   let j=i+dy*w+dx;if(j<0||j>=Z.length||x+dx<0||x+dx>=w||seen[j]||Z[j]===NO||Z[j]>=level)continue;
   seen[j]=1;points.push(j)
  }
 }
 return {points,a,level,area,volume,depth}
}
// Only test a short, downhill chord below one local summit. No geological claim.
function budget(t,L,c){
 const Y=.0864*(c.days??365), intake=Y*c.q,loss=intake*c.loss/100;
 const lift=Math.max(0,t.up-(c.bore&&t.tunnel?t.tunnel.up:0)),blocked=!c.pump&&lift>0;
 let sideBlocked=0,sideEvap=0,sidePower=0,reachableVolume=0;
 for(const lake of (L.items||[])){
  const climb=lake.branch?.up||0, replacement=lake.area*c.evap/1000;
  lake.feedBlocked=lake.enabled&&climb>0&&!c.pump;
  lake.makeupMW=0;
  if(!lake.enabled)continue;
  if(lake.feedBlocked){sideBlocked++;sideEvap+=replacement;continue}
  reachableVolume+=lake.volume;
  // Annual target evaporation in million m³ divided by operating days in
  // 0.0864-day units yields the seasonal replacement rate in m³/s.
  if(c.pump&&climb>0&&Y>0&&c.q>0){
   lake.makeupMW=9.81*climb*replacement/(750*Y);
   sidePower+=1000*lake.makeupMW
  }
 }
 const evap=Math.max(0,L.area*c.evap/1000-sideEvap),margin=intake-loss-evap;
 const flow=blocked?0:Math.max(0,margin),energy=9.81*c.q*lift/.75/1000;
 const reserve=flow*(c.reserve/100),irrig=Math.max(0,flow-reserve)*1e6*0.8/(10*c.crop);
 return {intake,loss,evap,margin,lift,blocked,flow,energy,irrig,reserve,sideBlocked,sideEvap,sidePower,reachableVolume,
  fillYears:!L.volume?0:(!blocked&&!sideBlocked&&margin>0?L.volume/margin:Infinity),
  turbines:Math.ceil((energy+sidePower/1000)/(3*c.cf/100)),kwh:lift*9.81/3600/.75}
}
const northRoutes={
 libya:['Egypt → Libya','Gulf of Sidra','Mediterranean Sea','nile',targets.libya,[13,19,35,34]],
 west:['Mali → Algeria → Mali → Mauritania → Western Sahara','Dakhla coast','Atlantic Ocean','niger',targets.west,[-18,12,0,27]],
 mauritania:['Mali → Algeria → Mali → Mauritania → Western Sahara → Mauritania','Mauritanian coast','Atlantic Ocean','niger',targets.mauritania,[-18,12,0,27]]
};
const northSpec={id:'north',w:1710,h:900,p:30,l:-18,n:39};
function northGrid(g,key){
 let [country,dest,sea,srcID,to,[w,s,e,n]]=northRoutes[key];
 let source=specs[srcID];
 const p=g.p,left=(w-g.l)*p,top=(g.n-n)*p,W=(e-w)*p,H=(n-s)*p;
 return {...g,...cutArrays(g,left,top,W,H),l:w,n:n,display:source.display,dest,ex:Math.max(14,Math.round(H*.09)),src:source.src,to,region:key}
}
function cutArrays(g,left,top,w,h){
 const Z=new Int16Array(w*h),veg=new Uint8Array(Math.ceil(Z.length/8)),mask=new Uint8Array(w*h);
 for(let j=0;j<h;j++)for(let i=0;i<w;i++){
  const k=j*w+i,q=(top+j)*g.w+left+i;Z[k]=g.Z[q];veg[k>>3]|=green(g,q)<<(k&7);mask[k]=g.mask[q];
  if(mask[k]>=32&&((i===0&&(mask[k]>>5)===1)||(i===w-1&&(mask[k]>>5)===2)||(j===0&&(mask[k]>>5)===3)||(j===h-1&&(mask[k]>>5)===4)))mask[k]&=31;
 }
 return {Z,veg,mask,left,top,w,h,passCache:new Map()}
}

;
const cases={
 nile:['Africa','Nile near Kom Ombo','Western Desert · El Alamein coast · Mediterranean Sea','Egypt','The line follows low ground in the Nile valley before turning west across the desert. A new channel would have to protect existing farms and water users.'],
 niger:['Africa','Niger near Diré','Sahara · Gulf of Gabès · Mediterranean Sea','Mali → Algeria → Tunisia','The Niger normally reaches the Atlantic in Nigeria. This route to Tunisia crosses a drainage divide. Compare its lift with the Atlantic alternatives.'],
 indus:['Asia','Indus near Sukkur','Lower Indus plain · Arabian Sea','Pakistan','The route traverses an arid climate zone with existing farms and wetlands. The Indus delta depends on river flow and sediment.'],
 user:['World','Mapped river','Sea coast','Custom','Coarse world screening only. Confirm the river, valley floor, outlet and environmental flows using local data.']
};
const coastalRoutes={nile:'the Mediterranean Sea',niger:'the Mediterranean Sea',indus:'the Arabian Sea'};
for(const [id,[place,dest,sea,srcID]] of Object.entries(northRoutes)){
 cases[id]=['Africa',srcID==='nile'?'Nile near Kom Ombo':'Niger near Diré',dest+' · '+sea,place,srcID==='nile'?'This longer branch follows low ground in the Sahara to the coast east of Sirte. Depressions along the way may require pumping.':'A western alternative across the Sahara. The lowest pass can involve a long detour and repeated border crossings.'];
 coastalRoutes[id]='the '+sea
}
const mapKey=k=>Object.hasOwn(northRoutes,k)?'north':k==='user'?'world':k;
specs.nile.display='Nile';specs.niger.dest='Gulf of Gabès';specs.world.display='World';specs.north=northSpec;
for(const [k,[display,dest,src,to,box]] of Object.entries(places)){
 if(k==='nile'||k==='niger'){Object.assign(specs[k],{display,dest,src,to});continue}
 const [l,s,e,n]=box;
 specs[k]={id:k,w:(e-l)*60,h:(n-s)*60,l,n,p:60,display,dest,src,to,ex:k==='indus'?48:24};
 const m=regionalInfo[k];if(!m)continue;
 cases[k]=[m.continent,m.source,m.region+' · '+m.outlet,m.country,m.note];
 coastalRoutes[k]='the '+m.outlet
}
// Storage in a terrain depression is gross space below the target water level.
// Existing water, sediments, seepage and property rights are unknown.
// Side channels start on the proposed route. Their centres, elevations and
// distances all come from the same regional land grid as the main profile.
function planLakes(G,t,natural=true){
 const {path}=t,{Z,w,h,mask}=G,N=Z.length, end=path.length-1,sites=[];
 if(end<2)return sites;
 const km=111.195/G.p, est=n=>km*cos(rad*(G.n-(n+.5)/G.p));
 const trunk=new Uint8Array(N),river=new Uint8Array(N),used=new Uint8Array(N),diags=new Uint8Array(N);
 const diag=(a,b)=>Math.min(a%w,b%w)+Math.min(Math.floor(a/w),Math.floor(b/w))*w;
 function reserve(line){
  for(let i=1;i<line.length;i++){
   let a=line[i-1],b=line[i];
   if(a%w!==b%w&&Math.floor(a/w)!==Math.floor(b/w))diags[diag(a,b)]=1;
  }
 }
 reserve(path);
 for(const i of path)trunk[i]=1;
 for(let i=0;i<N;i++)if(mask[i]&16)river[i]=1;
 // Rasterise the actual polyline overlays too, including intermittent wadis.
 for(const line of G.lines||[]){
  for(let j=1;j<line.length;j++){
   const [x0,y0]=line[j-1],[x1,y1]=line[j],x=(x0-G.l)*G.p,y=(G.n-y0)*G.p,dx=(x1-x0)*G.p,dy=(y0-y1)*G.p;
   if(Math.min(x,x+dx)>w+1||Math.max(x,x+dx)<-1||Math.min(y,y+dy)>h+1||Math.max(y,y+dy)<-1)continue;
   const n=Math.max(1,Math.ceil(Math.hypot(dx,dy)*4));
   for(let p=0;p<=n;p++){
    let u=x+dx*p/n,v=y+dy*p/n,U=Math.floor(u),V=Math.floor(v);
    for(let i=Math.max(0,U-1);i<=Math.min(w-1,U+1);i++)for(let r=Math.max(0,V-1);r<=Math.min(h-1,V+1);r++)
     if((u-i-.5)**2+(v-r-.5)**2<.84**2)river[r*w+i]=1;
   }
  }
 }
 const clear=new Uint16Array(N).fill(10000);
 for(let i=0;i<N;i++){
  if(trunk[i]||river[i])clear[i]=0;
  else clear[i]=1+Math.min(i%w?clear[i-1]:10000,i>=w?clear[i-w]:10000,i%w&&i>=w?clear[i-w-1]:10000,i%w<w-1&&i>=w?clear[i-w+1]:10000);
 }
 for(let i=N-1;i>=0;i--)clear[i]=Math.min(clear[i],1+Math.min(i%w<w-1?clear[i+1]:10000,i<N-w?clear[i+w]:10000,i%w&&i<N-w?clear[i+w-1]:10000,i%w<w-1&&i<N-w?clear[i+w+1]:10000));
 let span=Math.max(...path.map(i=>i%w))-Math.min(...path.map(i=>i%w));
 span=Math.max(span,(Math.max(...path)-Math.min(...path))/w);
 const goal=clip(Math.round(span*.17),3,G.id==='world'?6:70);
 const spacing=Math.max(1,Math.round(end*.10));
 // One bounded search for each reach. Distance, climb, proximity to the
 // trunk and proximity to the other sites all enter the selection.
 const F=natural?fillSurface(G):null;
 const parent=new Int32Array(N),origin=new Int32Array(N),rise=new Float64Array(N),routeCost=new Float64Array(N),length=new Float64Array(N);
 for(const target of [.22,.50,.78]){
  
  function find(wide){
   const queue=[];
   routeCost.fill(Infinity);
   function push(i,cost){
    let n=queue.length;
    while(n>0){let a=(n-1)>>1;if(queue[a][0]<=cost)break;queue[n]=queue[a];n=a}
    queue[n]=[cost,i]
   }
   function pop(){
    const next=queue[0],last=queue.pop();
    if(queue.length){
     let a=0;
     while(2*a+1<queue.length){let b=2*a+1;if(b+1<queue.length&&queue[b+1][0]<queue[b][0])b++;if(queue[b][0]>=last[0])break;queue[a]=queue[b];a=b}
     queue[a]=last;
    }
    return next
   }
   for(let a=wide?0:1;a<end;a++){
    if(!wide&&Math.abs(a/end-target)>.15&&a!==Math.round(end*target))continue;
    if(sites.some(s=>Math.abs(s.a-a)<(wide?1:spacing)))continue;
    const i=path[a],cost=Math.abs(a/end-target)*goal*1.1;
    routeCost[i]=cost;parent[i]=-1;rise[i]=0;length[i]=0;origin[i]=a;push(i,cost);
   }
   let best=-1,score=-Infinity,count=0;
   while(queue.length&&count++<65000){
    const [cost,i]=pop();if(routeCost[i]!==cost)continue;
    const a=origin[i],j0=path[a],x=i%w,y=i/w|0;
    const dx=x-j0%w,dy=y-(j0/w|0),len=length[i],clearance=clear[i];
    if(!trunk[i]&&clearance>0&&mask[i]<32&&!used[i]){
     const sep=sites.reduce((n,s)=>Math.min(n,Math.hypot(x-s.branch.end%w,y-(s.branch.end/w|0))),1e6);
     const naturalBonus=F&&F[i]-Z[i]>=2?.85:0;
     let merit=2.7*Math.min(clearance/goal,1)+.62*Math.min(Math.hypot(dx,dy)/goal,1)
       - .26*len/goal - 1.8*Math.abs(a/end-target) - .56*Math.log1p(rise[i]) + naturalBonus
       - Math.max(0,1-sep/goal)*2.5 - (green(G,i)?.22:0);
     if(G.display==='Nile')merit+=1.55*Math.min(1,Math.max(0,-dx)/goal)+.8*Math.min(1,Math.abs(dy)/goal)+(G.id==='nile'?1.5*Math.min(clearance/goal,1)-.8*Math.max(0,Math.sign(dx)):0);
     if(merit>score){best=i;score=merit}
    }
    if(len>=goal*2.35)continue;
    const east=est(y);
    for(let dv=-1;dv<=1;dv++)for(let du=-1;du<=1;du++){
     const j=i+dv*w+du;
     if(!du&&!dv||x+du<0||x+du>=w||j<0||j>=N||used[j]||trunk[j]||!mask[j]||Z[j]===NO)continue;
     if(du&&dv&&(!mask[i+du]||!mask[i+dv*w]||diags[diag(i,j)]))continue;
     const lengthKm=du?(dv?Math.hypot(km,(east+est(y+dv))*.5):east):km;
     const dz=Z[j]-Z[i];if(Math.abs(dz)>9.99*lengthKm)continue;
     const unit=du&&dv?Math.SQRT2:1,up=Math.max(0,dz),next=cost+unit+up*2.3+(river[j]?1.5:0);
     if(next>=routeCost[j])continue;
     routeCost[j]=next;parent[j]=i;origin[j]=a;rise[j]=rise[i]+up;length[j]=len+unit;push(j,next)
    }
   }
   if(best<0)return null;
   const a=origin[best],side=[];
   for(let i=best;i>=0;i=parent[i])side.push(i);
   side.reverse();
   const xy=side.map(i=>ll(G,i)),h=side.map(i=>Z[i]),s=[0];
   let up=0;
   for(let j=1;j<side.length;j++){s[j]=s[j-1]+dist(xy[j-1],xy[j]);up+=Math.max(0,h[j]-h[j-1])}
   return {a,kind:'built',maxDepth:10,spillDepth:null,fraction:t.s[a]/t.km,point:xy.at(-1),branch:{anchor:a,path:side,xy,h,s,end:best,km:s.at(-1),up}};
  }
  const site=find(false)||find(true);
  if(!site)continue;
  const {branch:b}=site;
  reserve(b.path);
  for(const i of b.path)used[i]=1;
  if(natural&&F[b.end]-Z[b.end]>=2){
   const fullDepth=F[b.end]-Z[b.end];
   for(let depth=Math.min(10,fullDepth);depth>=1;depth--){
    const bowl=basin(G,{path:[b.end],basin:{a:0,depth}},depth);
    if(bowl.points.length<2||bowl.points.some(i=>river[i]||trunk[i]||!mask[i]||used[i]&&!b.path.includes(i)))continue;
    for(const i of bowl.points)used[i]=1;
    site.kind='natural';site.maxDepth=depth;site.spillDepth=fullDepth;
    break;
   }
  }
  sites.push(site);
 }
 return sites.sort((s,r)=>s.a-r.a);
}
function estimateLakes(G,t,sites,settings=[]){
 const out={area:0,volume:0,points:[],items:[]};
 for(const [n,site] of sites.entries()){
  const {a,kind,maxDepth}=site,entry=settings[n],d=Number(entry?.depth);
  const depth=entry?.enabled&&Number.isFinite(d)?clip(d,0,maxDepth):0;
  const item={a,kind,maxDepth,point:site.point,branch:site.branch,spillDepth:site.spillDepth,enabled:depth>0,depth,points:[],area:0,volume:0};
  if(depth>0&&kind==='natural'){
   Object.assign(item,basin(G,{path:[site.branch.end],basin:{a:0,depth:maxDepth}},depth),{a});
   for(const i of item.points)out.points.push(i);
  }else if(depth>0&&kind==='built'){
   // Circular frustum, flat floor radius 250 m, sides 3 horizontal to 1
   // vertical. Area in km² and volume in million m³. Marker only.
   const r=250,R=r+3*depth;
   item.area=Math.PI*R*R/1e6;
   item.volume=Math.PI*depth*(r*r+r*R+R*R)/3e6;
  }
  out.area+=item.area;
  out.volume+=item.volume;
  out.items.push(item);
 }
 return out;
}

module.exports={grid,cell,ll,solve,planLakes,estimateLakes,budget,cases,coastalRoutes,northGrid,mapKey,specs};
