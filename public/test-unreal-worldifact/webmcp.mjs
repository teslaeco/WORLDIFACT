/** Optional browser-native WebMCP. No HTTP MCP server or provider access. */
const schema = properties => ({type:'object',properties,additionalProperties:false});
function argumentsOnly(input, allowed) {
  const value=input ?? {};
  if(typeof value!=='object' || Array.isArray(value) || Object.keys(value).some(key=>!allowed.includes(key))) throw Error('Unsupported tool arguments');
  return value;
}
function notCancelled(context) {
  if(context?.signal?.aborted) throw new DOMException('Tool cancelled','AbortError');
}
export function createGalleryTools({catalog,getSelected,selectView}) {
  if(!Array.isArray(catalog?.assets) || !catalog.assets.length)throw Error('Asset catalog unavailable');
  const ids=catalog.assets.map(asset=>asset.id);
  if(ids.some(id=>typeof id!=='string') || new Set(ids).size!==ids.length)throw Error('Invalid asset identifiers');
  const assetById=id=>{const asset=catalog.assets.find(item=>item.id===id);if(!asset)throw Error('Unknown asset identifier');return asset;};
  const summary=asset=>({id:asset.id,name:asset.name,triangles:asset.triangles,mesh_objects:asset.mesh_objects,
    glb_bytes:asset.glb_bytes,view_count:asset.views.length,unreal_verified:asset.unreal_verified===true});
  const inspect=id=>{const asset=assetById(id);return {...summary(asset),description:asset.description,
    materials:asset.material_status,coordinate_frame:asset.coordinate_frame,glb_sha256:asset.glb_sha256,
    downloads:{glb:asset.glb,blend:asset.blend},views:asset.views.map((view,index)=>({index,label:view.label,
      image:view.path,source_png_sha256:view.source_png_sha256,source_sha256:view.source_sha256}))};};
  return [
    {name:'worldifact_gallery_catalog',description:'Read the published asset catalog and current selection. Does not load models or contact a generation provider.',
      inputSchema:schema({}),annotations:{readOnlyHint:true,consequentialHint:false,untrustedContentHint:true},
      execute(input,context){notCancelled(context);argumentsOnly(input,[]);return {assets:catalog.assets.map(summary),selected:getSelected(),engine_status:catalog.assets.some(a=>a.unreal_verified===true)?'See individual asset import receipts':'Unreal import unverified'};}},
    {name:'worldifact_gallery_inspect_asset',description:'Read geometry counts, material limitations, hashes and available rendered views for a published asset.',
      inputSchema:{...schema({assetId:{type:'string',enum:ids}}),required:['assetId']},
      annotations:{readOnlyHint:true,consequentialHint:false,untrustedContentHint:true},
      execute(input,context){notCancelled(context);const {assetId}=argumentsOnly(input,['assetId']);return inspect(assetId);}},
    {name:'worldifact_gallery_select_view',description:'Select an existing asset and rendered image in this tab. Changes only local presentation; never loads the GLB, starts compute, edits models or persists data.',
      inputSchema:{...schema({assetId:{type:'string',enum:ids},viewIndex:{type:'integer',minimum:0,maximum:9}}),required:['assetId','viewIndex']},
      annotations:{readOnlyHint:false,consequentialHint:false,untrustedContentHint:true},
      execute(input,context){notCancelled(context);const {assetId,viewIndex}=argumentsOnly(input,['assetId','viewIndex']);
        const asset=assetById(assetId);
        if(!Number.isInteger(viewIndex)||viewIndex<0||viewIndex>=asset.views.length)throw Error('Unknown rendered view');
        selectView(assetId,viewIndex);return {selection_updated:true,selected:getSelected(),view:inspect(assetId).views[viewIndex],model_download_started:false};}}
  ];
}
export async function registerGalleryTools(options, suppliedContext) {
  const modelContext=suppliedContext ?? globalThis.document?.modelContext ?? globalThis.navigator?.modelContext;
  if(typeof modelContext?.registerTool!=='function')return {available:false,reason:'WebMCP API unavailable',dispose:()=>{}};
  const controller=new AbortController();
  try {
    for(const tool of createGalleryTools(options))await modelContext.registerTool(tool,{signal:controller.signal});
    return {available:true,reason:'Registered using the browser WebMCP API',dispose:()=>controller.abort()};
  } catch(error) {
    controller.abort();
    return {available:false,reason:'WebMCP registration failed: '+String(error?.message||error),dispose:()=>{}};
  }
}
