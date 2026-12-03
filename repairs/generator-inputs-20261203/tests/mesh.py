from playwright.sync_api import sync_playwright
from pathlib import Path
from urllib.parse import urlsplit
import hashlib,json,os,tempfile,urllib.request
files=Path(__file__).resolve().parents[1]
cache=tempfile.TemporaryDirectory()
src=Path(cache.name)
(src/'file-input.js').write_bytes((files/'file-input.js').read_bytes())
for name,digest in {'silhouette.js': 'ab19bb0a76f2177ebb4c546dff5cda3520a81ed81e679915ec2c577891b1e444', 'finish.js': '86c36911b7638e2d90173be452014119d7980f6bff56a7b1352416f7c8714e1b', 'web-surface.js': 'd76ea13e0affc3135e49e77edf9a0cccada61e36332fea7db73a237778a62736'}.items():
 local=os.environ.get('WF_FIXTURE_MODULES')
 data=(Path(local)/name).read_bytes() if local else urllib.request.urlopen('https://worldifact.com/world/assets/generator-v21/'+name,timeout=30).read()
 assert hashlib.sha256(data).hexdigest()==digest,name
 (src/name).write_bytes(data)
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_BINARY'),args=['--no-sandbox'])
 pg=b.new_page()
 def routes(r):
  name=urlsplit(r.request.url).path.lstrip('/')
  return r.fulfill(content_type='text/javascript',body=(src/name).read_bytes()) if name.endswith('.js') else r.fulfill(content_type='text/html',body='<!doctype html><p>Mesh fixture</p>')
 pg.route('**/*',routes);pg.goto('http://localhost/')
 results=pg.evaluate("""async () => {
   const {fromSilhouettes}=await import('./silhouette.js');
   const {encodeReference}=await import('./file-input.js');
   const img=(width,round,view) => {
    const canvas=document.createElement('canvas');canvas.width=160;canvas.height=160;
    const c=canvas.getContext('2d');c.fillStyle='#b62f37';c.beginPath();
    if(round){c.ellipse(80,80,width/2,60,0,0,2*Math.PI);c.fill();}else c.fillRect(80-width/2,20,width,120);
    return {name:view,view,dataUrl:encodeReference(canvas)};
   };
   const result=[];
   for(const [front,side,round] of [[120,36,false],[120,96,false],[120,96,true]]){
     const glb=await fromSilhouettes([img(front,round,'front'),img(side,round,'left')],'basic',1024);
     const data=await glb.arrayBuffer(), v=new DataView(data), length=v.getUint32(12,true);
     if(v.getUint32(0,true)!==0x46546c67||v.getUint32(8,true)!==data.byteLength)throw Error('invalid GLB');
     const doc=JSON.parse(new TextDecoder().decode(new Uint8Array(data,20,length)));
     const element=doc.meshes[0].primitives[0];const pos=doc.accessors[element.attributes.POSITION], idx=doc.accessors[element.indices], bin=20+length+8;
     const values=new Float32Array(data,bin+doc.bufferViews[pos.bufferView].byteOffset+(pos.byteOffset||0),pos.count*3);
     const hex=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',values)),v=>v.toString(16).padStart(2,'0')).join('');
     result.push({front,side,round,vertices:pos.count,triangles:idx.count/3,width:pos.max[0]-pos.min[0],depth:pos.max[2]-pos.min[2],geometrySha256:hex,views:doc.asset.extras.referenceViews});
   }
   return result;
 }""")
 print(json.dumps(results,indent=2))
 assert all(x['views']==['front','left'] and x['triangles']>100 for x in results)
 assert len(set(x['geometrySha256'] for x in results))==3
 assert results[1]['depth']/results[0]['depth']>2.5
 assert results[1]['triangles']!=results[2]['triangles']

