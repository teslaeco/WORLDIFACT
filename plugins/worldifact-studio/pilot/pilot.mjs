import {AccountError} from './server/accounts.ts'
import studio from './server/entry.ts'

export default {async fetch(request,env,ctx) {
  // The listener is a private Unix socket. Use only the configured external origin.
  const resource=new URL(env.MCP_RESOURCE_URL), target=new URL(request.url)
  if(target.host!==resource.host)return new Response(null,{status:404})
  target.protocol='https:'
  const ids=(env.PILOT_SUBJECTS||'').split(',')
  if(ids.length!==2 || ids[0]===ids[1] || ids.some(x=>!(/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/).test(x)))return new Response(null,{status:503})
  const post=(path,body)=>env.PRIVATE_STORE.fetch('http://store'+path,{method:'POST',body:JSON.stringify(body)})
  async function kv(op,args) {
    const r=await post('/kv',{op,args})
    if(r.status!==200)throw Error('Studio storage unavailable')
    return r.json()
  }
  const bindings={...env,OAUTH_KV:Object.fromEntries(['get','put','delete','list'].map(op=>[op,(...args)=>kv(op,args)])),
    STUDIO_CLAIMS:{fetch:(_url,init)=>post('/claim',init.body)},
    STUDIO_LIMITS:{fetch:(_url,init)=>post('/limit',JSON.parse(init.body))}}
  try{return await studio.fetch(new Request(target,request),bindings,ctx)}
  catch(error){return new Response(null,{status:error instanceof AccountError && (error.status===401 || error.status===403)?error.status:503,headers:{'Cache-Control':'no-store'}})}
}}
