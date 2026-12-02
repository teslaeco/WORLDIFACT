const base='/test-unreal-worldifact/';
const prefix='review/unreal-worldifact/20261202/music-v1/';
const allowlist = /*ALLOWLIST*/;
const headers={
 'X-Content-Type-Options':'nosniff',
 'Referrer-Policy':'no-referrer',
 'X-Frame-Options':'SAMEORIGIN',
 'Permissions-Policy':'camera=(), microphone=(), geolocation=()',
 'Content-Security-Policy':"default-src 'none'; script-src 'self' 'unsafe-inline' https://static.cloudflareinsights.com; style-src 'self'; img-src 'self' data: blob:; connect-src 'self' blob:; base-uri 'none'; frame-ancestors 'self'; form-action 'none'",
};
export default {async fetch(request,env){
 const url=new URL(request.url);
 if(!['GET','HEAD'].includes(request.method))return new Response('Method not allowed',{status:405,headers:{...headers,Allow:'GET, HEAD'}});
 if(!['worldifact.com','www.worldifact.com'].includes(url.hostname))return new Response('Not found',{status:404,headers});
 if(url.pathname===base.slice(0,-1))return new Response(null,{status:308,headers:{...headers,Location:base}});
 if(!url.pathname.startsWith(base))return new Response('Not found',{status:404,headers});
 let path=url.pathname.slice(base.length)||'index.html';
 if(!Object.prototype.hasOwnProperty.call(allowlist,path))return new Response('Not found',{status:404,headers});
 const meta=allowlist[path];
 const object=await env.REVIEW_ASSETS.get(prefix+path);
 if(!object)return new Response('Asset temporarily unavailable',{status:503,headers:{...headers,'Cache-Control':'no-store'}});
 const responseHeaders={...headers,'Content-Type':meta.type,'Content-Length':String(object.size),ETag:object.httpEtag,'Cache-Control':['.html','.json','.js','.mjs','.css'].some(ext=>path.endsWith(ext))?'no-cache':'public, max-age=3600'};
 if(path.endsWith('.blend'))responseHeaders['Content-Disposition']='attachment; filename="'+path.split('/').pop()+'"';
 return new Response(request.method==='HEAD'?null:object.body,{headers:responseHeaders});
}};
