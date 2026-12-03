const BASE = '/portal/games/unreal-studio/';
const DESKTOP = BASE + 'desktop/';
const CANON = 'https://worldifact.com';
const SOURCE = '/worldifact-edge/';
const TITLE = 'Epic Games · Pulpit WORLDIFACT';
const ACCOUNT = '/account';
const PROOF = CANON + '/portal/games/roblox-creator/plan.json';
const WS = 'websockify';
const VIEWER = 'worldifact-vnc.html';

function headers(type) {
  return new Headers({
    'Content-Type': type,
    'Cache-Control': 'private, no-store',
    'Referrer-Policy': 'no-referrer',
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'SAMEORIGIN',
    'X-Robots-Tag': 'noindex, nofollow',
    'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
    'Content-Security-Policy': "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; font-src 'self'; connect-src 'self' wss://worldifact.com; worker-src 'self' blob:; frame-ancestors 'self'; form-action 'self'; base-uri 'none'",
  });
}
function reply(req, body, status, type='text/plain; charset=utf-8') {
  return new Response(req.method === 'HEAD' ? null : body, {status, headers:headers(type)});
}
function json(req, object, status=200) {
  return reply(req, JSON.stringify(object), status, 'application/json');
}
const style = `
:root{color-scheme:dark;font-family:system-ui,sans-serif;color:#f4f2e9;background:#111b19}*{box-sizing:border-box}body{min-height:100svh;display:grid;align-content:center;margin:0;padding:clamp(20px,6vw,90px)}main{width:min(100%,580px);margin:auto}header{color:#77cdb1;font-size:.85rem;letter-spacing:.14em}h1{font-size:clamp(2.1rem,8vw,4rem);line-height:1.06;letter-spacing:-.05em;margin:.45em 0}p{color:#cbd8d1;line-height:1.55}a,button{font:inherit;border-radius:.6rem}a{color:#abebd6}button,.button{display:inline-block;color:#101b17;background:#aee8cd;border:0;padding:.8rem 1.2rem;font-weight:650;text-decoration:none;cursor:pointer}button:disabled{opacity:.65;cursor:wait}#status{min-height:1.65em}small{color:#a1b4a8}footer{margin-top:1.8rem}a:focus-visible,button:focus-visible{outline:3px solid #fff;outline-offset:4px}
`;
function page(req, owner) {
  const content=owner
    ? '<p>Otwórz linuksowy pulpit z Epic Games Launcherem. Mysz i klawiaturę ekranową włączysz przyciskiem WORLDIFACT w oknie pulpitu.</p><button id="open">Otwórz pulpit Epic</button><p id="status" role="status"></p><small id="cost"></small><script src="./portal.js" defer></script>'
    : '<p>Zaloguj się na konto właściciela WORLDIFACT, aby otworzyć pulpit i wpisać dane logowania bezpośrednio w Epic.</p><a class="button" href="'+ACCOUNT+'" target="_blank" rel="noopener">Zaloguj się w WORLDIFACT</a><footer><a href="./">Po zalogowaniu otwórz pulpit</a></footer>';
  const html='<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+TITLE+'</title><style>'+style+'</style><main><header>WORLDIFACT</header><h1>Pulpit Epic Games</h1>'+content+'</main></html>';
  return reply(req, html, 200, 'text/html; charset=utf-8');
}
const js = `
const btn=document.querySelector('#open'), status=document.querySelector('#status'), cost=document.querySelector('#cost');
const SHOW = './desktop/worldifact-vnc.html?autoconnect=1&resize=scale';
const stoppedLabel='Uruchom GPU i otwórz pulpit';
async function call(path, method='GET'){
  const response=await fetch('./api/'+path,{method,credentials:'same-origin',cache:'no-store',headers:method==='POST'?{'X-WF-Action':'desktop'}:{}});
  if(response.status===401||response.status===403)throw Error('Sesja wygasła. Zaloguj się ponownie na WORLDIFACT.');
  if(!response.ok)throw Error('Usługa nie odpowiedziała. Spróbuj ponownie za chwilę.');
  return response.json();
}
async function update(){
 const state=await call('status');
 if(state.ready){btn.textContent='Otwórz pulpit Epic';status.textContent='Pulpit jest gotowy.';cost.textContent=state.sessionEndsAt ? 'Zaplanowane wyłączenie GPU: '+new Intl.DateTimeFormat('pl-PL',{dateStyle:'short',timeStyle:'medium',timeZone:'Europe/Warsaw'}).format(new Date(state.sessionEndsAt))+' (czas polski).' : '';}
 else if(state.state==='stopped' && state.startEnabled){btn.textContent=stoppedLabel;status.textContent='GPU jest zatrzymane.';cost.textContent=state.priceLabel||'Start uruchamia naliczanie opłaty RunPod.';}
 else if(state.state==='running'||state.state==='starting'){btn.textContent='Sprawdź gotowość pulpitu';status.textContent='GPU uruchomione. Oczekiwanie na prywatny pulpit.';}
 else{btn.textContent='Odśwież stan';status.textContent='Pulpit jest obecnie niedostępny.';}
 return state;
}
btn.addEventListener('click',async()=>{
 const permitsStart=btn.textContent===stoppedLabel; btn.disabled=true;
 try {
  let s=await update();
  if(s.ready){location.assign(SHOW);return;}
  if(!permitsStart||s.state!=='stopped'||!s.startEnabled)return;
  await call('start','POST');status.textContent='Uruchamianie GPU…';
  for(let i=0;i<40;i++){await new Promise(r=>setTimeout(r,3000));s=await update();if(s.ready){location.assign(SHOW);return;}}
 }catch(e){status.textContent=e.message;}finally{btn.disabled=false;}
});
update().catch(e=>{status.textContent=e.message;});
`;
async function authorized(req, env) {
  const cookie = req.headers.get('Cookie');
  if (!cookie || cookie.length>16384) return false;
  const res = await env.OWNER_GATE.fetch(new Request(PROOF,{method:'HEAD',headers:{Cookie:cookie},redirect:'manual'}));
  if(res.status>=500) throw Error('gate unavailable');
  return res.status === 200 && /^application\/json\b/i.test(res.headers.get('Content-Type')||'');
}
const b64=x=>btoa(String.fromCharCode(...new Uint8Array(x))).replace(/=/g,'').replace(/\+/g,'-').replace(/\//g,'_');
async function sign(env,method,path) {
  const bin=atob(env.EDGE_PRIVATE_KEY.replace(/-/g,'+').replace(/_/g,'/'));
  const key=await crypto.subtle.importKey('pkcs8',Uint8Array.from(bin,c=>c.charCodeAt(0)),'Ed25519',false,['sign']);
  const now=String(Math.floor(Date.now()/1000));
  const nonce=Array.from(crypto.getRandomValues(new Uint8Array(12)),c=>c.toString(16).padStart(2,'0')).join('');
  const message=['WF-EPIC-1',now,nonce,method,path].join('\n');
  return new Headers({'X-WF-Time':now,'X-WF-Nonce':nonce,'X-WF-Signature':b64(await crypto.subtle.sign('Ed25519',key,new TextEncoder().encode(message)))});
}
const isStatic=path=>path===VIEWER || path==='defaults.json'||path==='mandatory.json' || /^(?:app|core|vendor|worldifact-input)\/(?:[a-zA-Z0-9_-]+\/)*[a-zA-Z0-9_.-]+\.(?:js|json|css|svg|png|jpg|woff|ttf|ico|glb|mp3|oga)$/.test(path);
const PINNED_ORIGIN='https://rivlq09il68ufe-8888.proxy.runpod.net';
async function target(env,method,relative,ws) {
  const path=SOURCE+relative;
  const h=await sign(env,method,path);
  if(ws){h.set('Upgrade','websocket');h.set('Origin',CANON);if(ws==='binary')h.set('Sec-WebSocket-Protocol','binary');}
  return fetch(PINNED_ORIGIN+path,{method,headers:h,redirect:'manual',...(ws?{}:{signal:AbortSignal.timeout(15000)})});
}
async function ready(env) {
  try{const r=await target(env,'GET','ready',false);return r.status===200 && (await r.json()).ready===true;}catch{return false;}
}
async function power(env,action) {
  if(!env.EPIC_POWER)return {state:'unavailable',startEnabled:false};
  const r=await env.EPIC_POWER.fetch('https://power.internal/'+action,{method:action==='status'?'GET':'POST'});
  if(!r.ok)throw Error('power unavailable');
  const d=await r.json();
  const state=['running','stopped','starting','stopping'].includes(d.state)?d.state:'unavailable';
  return {state,startEnabled:d.startEnabled===true, ...(typeof d.priceLabel==='string'?{priceLabel:d.priceLabel.slice(0,150)}:{})};
}
export default {async fetch(req,env) {
 try {
  const u=new URL(req.url), p=u.pathname,m=req.method;
  if(u.origin!==CANON || /[%\\]/.test(p)||p.includes('//'))return reply(req,'Not found',404);
  if(p===BASE.slice(0,-1)&&m==='GET')return Response.redirect(CANON+BASE,308);
  if(!p.startsWith(BASE))return reply(req,'Not found',404);
  if(p===BASE&&['GET','HEAD'].includes(m)&&!u.search)return page(req, await authorized(req,env));
  if(p===BASE+'portal.js'&&['GET','HEAD'].includes(m)&&!u.search)return reply(req,js,200,'text/javascript; charset=utf-8');
  const isStatus=p===BASE+'api/status', isStart=p===BASE+'api/start', isStop=p===BASE+'api/stop';
  const resource = p.startsWith(DESKTOP)?p.slice(DESKTOP.length):'';
  if(!isStatus&&!isStart&&!isStop&&!isStatic(resource)&&resource!==WS)return reply(req,'Not found',404);
  if((isStart||isStop)?m!=='POST':!['GET','HEAD'].includes(m))return reply(req,'Method not allowed',405);
  if(u.search && !(resource===VIEWER && u.search==='?autoconnect=1&resize=scale'))return reply(req,'Bad request',400);
  if((isStart||isStop) && (req.headers.get('Origin')!==CANON||req.headers.get('X-WF-Action')!=='desktop'||req.body!==null))return reply(req,'Forbidden',403);
  if(resource===WS && (req.headers.get('Origin')!==CANON||req.headers.get('Upgrade')?.toLowerCase()!=='websocket'||m!=='GET'))return reply(req,'Forbidden',403);
  if(!await authorized(req,env))return reply(req,'Owner sign-in required',401);
  if(isStatus) {
   const online=await ready(env);if(online){
     const until=env.SESSION_END_AT;
     const deadline=typeof until==='string' && Number.isFinite(Date.parse(until)) ? {sessionEndsAt:until} : {};
     return json(req,{ready:true,state:'running',startEnabled:false,...deadline});
   }
   return json(req,{ready:false,...await power(env,'status')});
  }
  if(isStart||isStop)return json(req, await power(env,isStart?'start':'stop'));
  const ws=resource===WS;
  const protocols=(req.headers.get('Sec-WebSocket-Protocol')||'').split(',').map(x=>x.trim());
  const r=await target(env,m,resource,ws?(protocols.includes('binary')?'binary':'default'):false);
  if(ws && r.status===101 && r.webSocket){
    const result=new Headers();
    if(protocols.includes('binary') && r.headers.get('Sec-WebSocket-Protocol')==='binary')result.set('Sec-WebSocket-Protocol','binary');
    return new Response(null,{status:101,headers:result,webSocket:r.webSocket});
  }
  if(r.status!==200) return reply(req,r.status===404?'Not found':'Desktop unavailable',r.status===404?404:503);
  if(ws)return reply(req,'Desktop unavailable',503);
  const ct=r.headers.get('Content-Type')||'application/octet-stream';
  const out=headers(ct);
  return new Response(m==='HEAD'?null:r.body,{status:200,headers:out});
 } catch {return reply(req,'Desktop temporarily unavailable',503);}
}};
