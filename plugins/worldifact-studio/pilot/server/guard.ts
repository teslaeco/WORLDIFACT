// All unverified peers share a bucket. Never derive an identity from forwarding headers.
export function studioLimiter(service: Fetcher) {
  if (!service || typeof service.fetch !== 'function') throw Error('Studio limiter is required')
  return async (group:string,subject:string) => {
    const result=await service.fetch('https://studio-limiter.invalid/',{method:'POST',body:JSON.stringify({group,subject})})
    return result.status===204
  }
}
export async function guard(request:Request, allow:ReturnType<typeof studioLimiter>) {
  if (!await allow('global','studio') || !await allow('peer','unverified-peer')) return new Response(null,{status:429})
  const path=new URL(request.url).pathname
  if ((path.startsWith('/download/') && !await allow('download','unverified-peer')) ||
      (path==='/api/account/login' && !await allow('login','unverified-peer'))) return new Response(null,{status:429})
  const headers=new Headers(request.headers)
  for(const key of ['forwarded','x-forwarded-for','x-real-ip','cf-connecting-ip','true-client-ip']) headers.delete(key)
  const limit=8192
  if(Number(headers.get('content-length') || 0)>limit) return new Response(null,{status:413})
  const chunks:Uint8Array[]=[]
  let count=0
  if(request.body) {
    const reader=request.body.getReader()
    for(;;) {
      const {done,value}=await reader.read()
      if(done) break
      count+=value.length
      if(count>limit){await reader.cancel();return new Response(null,{status:413})}
      chunks.push(value)
    }
  }
  return new Request(request.url,{method:request.method,headers,body:request.body?new Blob(chunks):undefined,redirect:'manual'})
}
