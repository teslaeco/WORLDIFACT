import { accountApi,getVerifiedAccount } from './accounts.ts'
import { approved,getMcpOAuthSession, handleMcpOAuth, mcpOAuthBrokerConfig, type McpOAuthEnv, type McpOAuthContext } from './mcpOAuth.ts'
import { loginPage, loginScript } from './loginPage.ts'
// @ts-expect-error the isolated sample generator is a JavaScript entry point
import samples from '../engine.mjs'
import { guard,studioLimiter } from './guard.ts'
const scope='studio:samples'
const headers={ 'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer' }
const authPaths=new Set(['/api/account/config','/api/account/login','/api/account/oauth/google','/api/account/oauth/callback','/api/account/logout'])
const err=(status:number,error:string)=>Response.json({error},{status,headers})
const ids=(id:unknown)=>typeof id==='string'||Number.isSafeInteger(id)
const json=(id:unknown,result:unknown,status=200,extra:Record<string,string>={})=>Response.json({jsonrpc:'2.0',id:ids(id)?id:null,result},{status,headers:{...headers,...extra}})
async function smallBody(r: Request) {
 const reader=r.body?.getReader();let size=0;const chunks=[];if(!reader)throw new Error()
 const dec=new TextDecoder('utf-8',{fatal:true,ignoreBOM:false})
 while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>8192){await reader.cancel();throw new Error()} chunks.push(dec.decode(value,{stream:true}))}
 chunks.push(dec.decode());return chunks.join('')
}
// A single Studio isolate may process overlapping requests. The broker still
// verifies PKCE, client and audience and persists consumption before returning.
const exchanging = new Set<string>()
async function broker(request:Request, env:McpOAuthEnv, ctx:McpOAuthContext) {
 const path=new URL(request.url).pathname
 if(path!=='/oauth/token'||request.method!=='POST')return handleMcpOAuth(request,env,fetch,ctx)
 const params=new URLSearchParams(await request.clone().text())
 const code=params.get('code')
 if(!code || params.get('grant_type')!=='authorization_code')return handleMcpOAuth(request,env,fetch,ctx)
 const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(code))
 const key=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('')
 if(exchanging.has(key))return err(400,'invalid_grant')
 exchanging.add(key)
 try{return await handleMcpOAuth(request,env,fetch,ctx)}
 finally{exchanging.delete(key)}
}
export default { async fetch(r:Request,env:McpOAuthEnv,ctx:McpOAuthContext) {
 const allow=studioLimiter((env as any).STUDIO_LIMITS)
 const gated=await guard(r,allow);if(gated instanceof Response)return gated;r=gated
 env={...env,ACCOUNT_LIMITER:{limit:async ({key})=>({success:await allow('broker',key)})}}
 const u=new URL(r.url);let config
 try{config=mcpOAuthBrokerConfig(env)}catch{return err(503,'studio-login-not-configured')}
 if(u.origin!==config.issuer)return err(404,'not-found')
 if(u.pathname==='/login'&&r.method==='GET')return loginPage(r)
 if(u.pathname==='/studio-login.js'&&r.method==='GET')return loginScript()
 const oauth=await broker(r,env,ctx);if(oauth)return oauth
 if(authPaths.has(u.pathname))return (await accountApi(r,env))||err(404,'not-found')
 if(u.pathname==='/.well-known/oauth-protected-resource'||u.pathname==='/.well-known/oauth-protected-resource/mcp'){
  if(r.method!=='GET')return err(405,'method-not-allowed')
  return Response.json({resource:config.resource,authorization_servers:[config.issuer],bearer_methods_supported:['header'],scopes_supported:[scope]},{headers})
 }
 if(u.pathname.startsWith('/download/')){
  const user=(await getMcpOAuthSession(r,env))?.user || await getVerifiedAccount(r,env)
  if(!user)return err(401,'sign-in-required')
  if(!approved(env,user.id))return err(403,'outside-pilot')
  const id=u.pathname.slice('/download/'.length)
  if (!/^[0-9a-f-]{36}$/.test(id) || u.search) return err(404,'unknown-sample')
  const record=await env.OAUTH_KV.get<{owner:string,path:string}>('studio-download:'+id,'json')
  if (!record || record.owner!==user.id) return err(403,'sample-access-denied')
  const sampleURL=new URL(record.path,u.origin)
  if (sampleURL.origin!==u.origin || !sampleURL.pathname.startsWith('/download/')) return err(503,'invalid-sample')
  const sample=await samples.fetch(new Request(sampleURL,{method:r.method}),{PUBLIC_ORIGIN:config.issuer})
  const result=new Response(sample.body,sample)
  result.headers.set('Cache-Control','private, no-store')
  result.headers.set('Vary','Authorization, Cookie')
  return result
 }
 if(u.pathname==='/health'&&r.method==='GET')return Response.json({name:'WORLDIFACT Studio',mode:'account-required',billing:false},{headers})
 if(u.pathname!=='/mcp')return err(404,'not-found')
 if(r.method!=='POST')return new Response(null,{status:405,headers:{...headers,Allow:'POST'}})
 if(r.headers.has('origin')&&r.headers.get('origin')!==config.issuer)return err(403,'origin-not-allowed')
 if(!/^application\/json(?:\s*;|$)/i.test(r.headers.get('content-type')||''))return err(415,'json-required')
 let body:string,m
 try{body=await smallBody(r);m=JSON.parse(body)}catch{return err(400,'invalid-or-oversize-request')}
 const forward=()=>{const safeHeaders=new Headers(r.headers);safeHeaders.delete('Authorization');safeHeaders.delete('Cookie');return samples.fetch(new Request(u,{method:r.method,headers:safeHeaders,body}),{PUBLIC_ORIGIN:config.issuer})}
 if(m?.jsonrpc!=='2.0'||m.method!=='tools/call'&&m.method!=='tools/list')return forward()
 if(!ids(m.id))return err(400,'invalid-request-id')
 if(m.method==='tools/list'){
  const resp=await forward();const data=await resp.json()
  if(!data.result?.tools)return Response.json(data,{status:resp.status,headers})
  const securitySchemes = [{type:'oauth2',scopes:[scope]}]
  const tools = data.result.tools.map((tool: Record<string,unknown>) => ({
    ...tool,
    // Each successful sample call stores a fresh, owner-bound download handle.
    annotations: {
      readOnlyHint: false,
      destructiveHint: false,
      idempotentHint: false,
      openWorldHint: false,
    },
    securitySchemes,
    _meta: {securitySchemes},
  }))
  return json(m.id,{tools})
 }
 let auth
 try{auth=await getMcpOAuthSession(r,env)}catch{return err(503,'account-verification-unavailable')}
 if(!auth?.scopes.includes(scope)){
  const status=auth?403:401
  const reason=auth?'insufficient_scope':'invalid_token'
  const description=auth?'Connect with the studio:samples permission.':'Connect your WORLDIFACT account to use Studio.'
  const challenge='Bearer resource_metadata="'+config.issuer+'/.well-known/oauth-protected-resource/mcp", scope="'+scope+'", error="'+reason+'", error_description="'+description+'"'
  return json(m.id,{isError:true,content:[{type:'text',text:'Connect your WORLDIFACT account to use Studio.'}],_meta:{'mcp/www_authenticate':[challenge]}},status,{'WWW-Authenticate':challenge})
 }
 // Revalidated source identity is used internally; no account or credential is sent to the generator.
 if(!await allow('account',auth.user.id))return err(429,'account-rate-limit')
 if (!approved(env,auth.user.id)) return err(403,'outside-pilot')
  const response=await forward()
  const payload=await response.clone().json()
  const address=payload.result?.structuredContent?.downloadUrl
  if (!address) return response
  const generated=new URL(address)
  if (generated.origin!==u.origin || !generated.pathname.startsWith('/download/')) return err(503,'invalid-sample')
  const id=crypto.randomUUID()
  await env.OAUTH_KV.put('studio-download:'+id,JSON.stringify({owner:auth.user.id,path:generated.pathname+generated.search}),{expirationTtl:3600})
  const link=u.origin+'/download/'+id
  payload.result.structuredContent.downloadUrl=link
  for (const item of payload.result.content ?? []) if (item.type==='text') item.text=item.text.replaceAll(address,link)
  return Response.json(payload,{status:response.status,headers:{'Cache-Control':'private, no-store'}})
}};
