import {AccountError} from './server/accounts.ts'
import studio from './server/entry.ts'
import {studioSubjects} from './server/mcpOAuth.ts'

export default {async fetch(request,env,ctx) {
  // The listener is a private Unix socket. Use only the configured external origin.
  const resource=new URL(env.MCP_RESOURCE_URL), target=new URL(request.url)
  if(target.host!==resource.host)return new Response(null,{status:404})
  target.protocol='https:'
  if(!studioSubjects(env))return new Response(null,{status:503})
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
