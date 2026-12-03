const base='/test-unreal-worldifact/';
const prefix='review/unreal-worldifact/20261202/music-v1/';
const allowlist = /*ALLOWLIST*/{};
const headers={
 'X-Content-Type-Options':'nosniff',
 'Referrer-Policy':'no-referrer',
 'X-Frame-Options':'SAMEORIGIN',
 'Permissions-Policy':'camera=(), microphone=(), geolocation=()',
 'Content-Security-Policy':"default-src 'none'; script-src 'self' 'unsafe-inline' https://static.cloudflareinsights.com; style-src 'self'; media-src 'self'; img-src 'self' data: blob:; connect-src 'self' blob:; base-uri 'none'; frame-ancestors 'self'; form-action 'none'",
};
// Parts are immutable, privately stored objects selected by the build-time allowlist.
function multipartBody(bucket, parts) {
 let index=0, reader=null, remaining=0, cancelled=false;
 return new ReadableStream({
  async pull(controller) {
   try {
    while(!cancelled) {
     if(!reader) {
      if(index===parts.length){controller.close();return;}
      const part=parts[index];
      const object=await bucket.get(prefix+part.key,{onlyIf:{etagMatches:part.etag}});
      if(cancelled){if(object?.body)await object.body.cancel();return;}
      if(!object?.body || object.size!==part.size || object.etag!==part.etag){if(object?.body)await object.body.cancel();throw new Error('Part unavailable');}
      reader=object.body.getReader();remaining=part.size;
     }
     const chunk=await reader.read();
     if(cancelled)return;
     if(chunk.done){reader.releaseLock();reader=null;if(remaining!==0)throw new Error('Short part');index++;continue;}
     if(!(chunk.value instanceof Uint8Array))throw new Error('Invalid byte stream');
     remaining-=chunk.value.byteLength;
     if(remaining<0)throw new Error('Oversized part');
     controller.enqueue(chunk.value);return;
    }
   } catch {
    cancelled=true;
    if(reader){try{await reader.cancel();}catch{}reader=null;}
    controller.error(new Error('Asset transfer interrupted'));
   }
  },
  async cancel(reason){cancelled=true;if(reader){try{await reader.cancel(reason);}finally{reader=null;}}}
 },{highWaterMark:0});
}
const unavailable=()=>new Response('Asset temporarily unavailable',{status:503,headers:{...headers,'Cache-Control':'no-store'}});
export default {async fetch(request,env){
 const url=new URL(request.url);
 if(!['GET','HEAD'].includes(request.method))return new Response('Method not allowed',{status:405,headers:{...headers,Allow:'GET, HEAD'}});
 if(!['worldifact.com','www.worldifact.com'].includes(url.hostname))return new Response('Not found',{status:404,headers});
 if(url.pathname===base.slice(0,-1))return new Response(null,{status:308,headers:{...headers,Location:base}});
 if(!url.pathname.startsWith(base))return new Response('Not found',{status:404,headers});
 const relative=url.pathname.slice(base.length);
 if(['unreal-export','canopy-flight','tide-arena','listening-room'].includes(relative))return new Response(null,{status:308,headers:{...headers,Location:base+relative+'/'}});
 const path=['unreal-export/','canopy-flight/','tide-arena/','listening-room/'].includes(relative) ? relative+'index.html' : relative || 'index.html';
 if(!Object.prototype.hasOwnProperty.call(allowlist,path))return new Response('Not found',{status:404,headers});
 const meta=allowlist[path], bucket=env.REVIEW_ASSETS;
 let body=null,size,etag;
 try {
  if(meta.parts){
   // Preflight metadata before committing status 200. No part body is read for HEAD.
   let measured=0;
   for(const part of meta.parts){const info=await bucket.head(prefix+part.key);if(!info || info.size!==part.size || info.etag!==part.etag)return unavailable();measured+=info.size;}
   if(measured!==meta.size)return unavailable();
   size=measured;etag='"sha256-'+meta.sha256+'"';
   if(request.method!=='HEAD')body=multipartBody(bucket,meta.parts);
  }else{
   const object=await bucket[request.method==='HEAD'?'head':'get'](prefix+path);
   if(!object)return unavailable();
   size=object.size;etag=object.httpEtag;
   if(request.method!=='HEAD')body=object.body;
  }
 }catch{return unavailable();}
 const responseHeaders={...headers,'Content-Type':meta.type,'Content-Length':String(size),ETag:etag,'Cache-Control':['.html','.json','.js','.mjs','.css'].some(ext=>path.endsWith(ext))?'no-cache':'public, max-age=3600'};
 if(path.endsWith('.blend'))responseHeaders['Content-Disposition']='attachment; filename="'+path.split('/').pop()+'"';
 return new Response(body,{headers:responseHeaders});
}};
