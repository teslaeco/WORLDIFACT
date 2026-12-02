import {makeUnrealPackage} from './package.mjs';
import {safePath,canExportCatalogRow} from './catalog.mjs';
const $=id=>document.getElementById(id);
const local=$('local'), select=$('model'), make=$('make'), status=$('status'), progress=$('progress'), download=$('download');
const base=new URL('../',import.meta.url), entries=new Map();
let objectUrl;
function resetResult(){
  if(objectUrl)URL.revokeObjectURL(objectUrl);
  objectUrl=null;download.hidden=true;download.removeAttribute('href');status.textContent='';
  make.disabled=!select.value&&!local.files.length;
}
select.addEventListener('change',()=>{
  local.value='';resetResult();
  const row=entries.get(select.value), image=row?.image || row?.views?.[0]?.path;
  if(image && (safePath(image,'renders','.jpg')||safePath(image,'scenes','.png')||safePath(image,'canopy-flight/renders/ram-air-canopy','.png'))){
    $('preview').src=new URL(image,base);$('caption').textContent=row.name;
    $('preview').parentElement.hidden=false;
  }else $('preview').parentElement.hidden=true;
});
local.addEventListener('change',()=>{
  if(local.files.length)select.value='';
  $('preview').parentElement.hidden=true;resetResult();
});
async function loadCatalog(){
  const res=await fetch(new URL('catalog.json',base));
  if(!res.ok)throw Error();
  const catalog=await res.json();
  for(const row of [...(catalog.assets??[]),...(catalog.scenes??[catalog.scene])]){
    if(!canExportCatalogRow(row)||entries.has(row.glb))continue;
    entries.set(row.glb,row);select.add(new Option(row.name,row.glb));
  }
  const initial=[...entries.values()].find(x=>x.id==='condenser-microphone')||entries.values().next().value;
  if(initial&&!local.files.length){select.value=initial.glb;select.dispatchEvent(new Event('change'));}
}
loadCatalog().catch(()=>{status.textContent='Catalog unavailable. Select a local GLB to continue.'});
make.addEventListener('click',async()=>{
  resetResult();make.disabled=local.disabled=select.disabled=true;progress.hidden=false;progress.removeAttribute('value');
  try{
    const row=entries.get(select.value);
    let file=local.files[0];
    if(!file&&row){
      status.textContent='Downloading the selected GLB…';
      const res=await fetch(new URL(row.glb,base));
      if(!res.ok)throw Error('The selected model could not be downloaded.');
      file=await res.blob();
    }
    if(!file)throw Error('Choose a model or scene first.');
    status.textContent='Checking the geometry file and building the ZIP…';
    const result=await makeUnrealPackage(file,{expectedHash:row?.glb_sha256,onProgress(done,total){progress.max=total;progress.value=done}});
    objectUrl=URL.createObjectURL(result.blob);download.href=objectUrl;download.download=result.name;download.hidden=false;
    status.textContent='Package ready · '+(result.blob.size/1048576).toFixed(1)+' MiB';
    download.focus();
  }catch(error){status.textContent=error.message || 'Package failed.'}
  finally{progress.hidden=true;local.disabled=select.disabled=false;make.disabled=!select.value&&!local.files.length}
});
