// Real local HTTP checks of the assembled package; no browser is opened.
import assert from 'node:assert/strict';
import {readFile, writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {createServer} from 'node:http';
import {pathToFileURL} from 'node:url';
import path from 'node:path';

const directory=path.resolve(process.argv[2] || 'build');
const receipt=JSON.parse(await readFile(path.join(directory,'build-receipt.json'),'utf8'));
const source=await readFile(path.join(directory,'worker.mjs'));
assert.equal(createHash('sha256').update(source).digest('hex'),receipt.worker_sha256);
const {default:worker}=await import(pathToFileURL(path.join(directory,'worker.mjs')));
const server=createServer(async(req,res)=>{
  try{
    const response=await worker.fetch(new Request('https://worldifact.com'+req.url,{method:req.method,headers:req.headers}));
    res.writeHead(response.status,Object.fromEntries(response.headers));res.end(Buffer.from(await response.arrayBuffer()));
  }catch{res.writeHead(500);res.end('Unexpected local serving error');}
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const result={schema_version:1,status:'local_http_verified_not_browser_tested',browser_opened:false,extension_installed:false,remote_session_control:false,worker_sha256:receipt.worker_sha256,files:[]};
try{
  const origin=`http://127.0.0.1:${server.address().port}`,base=origin+'/tools/touch-control/';
  const redirect=await fetch(base,{redirect:'manual'});assert.equal(redirect.status,302);assert.equal(redirect.headers.get('location'),'/tools/touch-control/demo/');
  for(const [name,expected] of Object.entries(receipt.files)){
    const url=base+name,response=await fetch(url);
    assert.equal(response.status,200,name);assert.equal(response.headers.get('content-type'),expected.mime,name);
    const data=Buffer.from(await response.arrayBuffer()),sha=createHash('sha256').update(data).digest('hex');
    assert.equal(data.length,expected.size,name);assert.equal(sha,expected.sha256,name);
    const head=await fetch(url,{method:'HEAD'});assert.equal(head.status,200);assert.equal(head.headers.get('content-length'),String(expected.size));assert.equal((await head.arrayBuffer()).byteLength,0);
    assert.equal(head.headers.get('etag'),'"'+sha+'"');assert.ok(head.headers.get('content-security-policy').includes("script-src 'self'"));
    assert.ok(head.headers.get('content-security-policy').includes("connect-src 'none'"));
    result.files.push({path:name,bytes:data.length,sha256:sha,get_status:200,head_status:200,mime:expected.mime});
  }
  const page=await fetch(base);assert.ok(page.url.endsWith('/demo/'));const html=await page.text();
  assert.ok(!/<script\b[^>]*>\s*[^<\s]/i.test(html),'Inline scripts require separate CSP review');
  const resolved=[];
  for(const match of html.matchAll(/(?:src|href)=["']([^"']+)["']/g)){
    const resolvedUrl=new URL(match[1],page.url);
    if(resolvedUrl.origin!==origin)continue;
    const resource=await fetch(resolvedUrl);assert.equal(resource.status,200,resolvedUrl.pathname);
    resolved.push(resolvedUrl.pathname);
  }
  assert.ok(resolved.includes('/tools/touch-control/extension/editing.js'));
  assert.ok(resolved.includes('/tools/touch-control/worldifact-touch-control-extension.zip'));
  assert.equal((await fetch(base+'unlisted-secret.txt')).status,404);
  assert.equal((await fetch(base,{method:'POST'})).status,405);
  result.relative_links_verified=resolved;
  result.csp_observation='Static policy and resource URLs verified over HTTP; no actual browser CSP execution observed.';
  await writeFile(path.join(directory,'http-smoke.json'),JSON.stringify(result,null,2)+'\n');
  console.log(JSON.stringify({status:result.status,files:result.files.length,relative_links:resolved.length}));
}finally{await new Promise(resolve=>server.close(resolve));}
