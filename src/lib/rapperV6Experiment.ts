/** Local experimental asset contract. No hosted file claim and no provider execution. */
export const RAPPER_V6 = Object.freeze({
  id:'rapper-v6', title:'Sandstone Rapper V6', meshCount:803, triangles:797496,
  materials:23, textureSets:10, textureMaps:30,
  geometrySha256:'68d5869f16392f1c9fba13ffe5e976d661525364c8f29ddb43f5937c39a34af4',
  geometryBytes:18552348,
  previewSha256:'c74ee82b3f0c2da610aefa2090e296f5e9ab56a0d4adcf2223b9fd3701e10038',
  previewBytes:35309304,
  hostedModelUrl:null as string|null, gpuGenerated:false, referenceAccepted:false,
})
export const ROLE_BY_MATERIAL: Readonly<Record<string,string>>={
  sandstone:'stone','sandstone-shadow':'stone',hoodie:'hoodie','hoodie-dark':'hoodie',
  'hoodie-light':'hoodie',pants:'denim','pants-panel':'denim','cloth-stitch':'denim',
  cap:'cap','cap-seam':'cap','cap-strap':'cap','shoe-cream':'cream_leather',
  outsole:'cream_leather',white:'sclera','eye-specular':'sclera',
  'shoe-green':'green_suede','shoe-green-light':'green_suede',
  'outsole-green':'green_suede',gold:'gold','gold-shadow':'gold',
  amber:'eyes','amber-light':'eyes',pupil:'black_plastic','watch-dial':'black_plastic',
}
export type MapKind='baseColor'|'normal'|'metallicRoughness'
export type TextureEntry={role:string;kind:MapKind;bytes:Uint8Array}
const FILE=/^textures\/(stone|hoodie|denim|cap|cream_leather|green_suede|gold|eyes|sclera|black_plastic)\/(baseColor|normal|metallicRoughness)\.jpg$/
/** Supports only deterministic STORED material ZIPs; never runs archive code. */
export function readStoredTextureArchive(input:ArrayBuffer):TextureEntry[]{
  if(input.byteLength<80||input.byteLength>150*1024*1024)throw Error('Invalid texture pack size')
  const data=new DataView(input), decoder=new TextDecoder('utf-8',{fatal:true})
  let at=0,role=''
  const seen=new Set<string>(), entries:TextureEntry[]=[]
  while(at+4<=data.byteLength){
    const sig=data.getUint32(at,true)
    if(sig===0x02014b50||sig===0x06054b50)break
    if(sig!==0x04034b50||at+30>data.byteLength)throw Error('Invalid ZIP header')
    const flags=data.getUint16(at+6,true),method=data.getUint16(at+8,true)
    const compressed=data.getUint32(at+18,true),raw=data.getUint32(at+22,true)
    const nl=data.getUint16(at+26,true),extra=data.getUint16(at+28,true)
    if(flags&0x0009||method!==0||compressed!==raw||compressed>90*1024*1024)throw Error('Only stored material ZIP supported')
    const from=at+30,to=from+nl,start=to+extra,end=start+compressed
    if(end>data.byteLength||!nl)throw Error('Truncated ZIP entry')
    const name=decoder.decode(new Uint8Array(input,from,nl)),match=FILE.exec(name)
    if(!match||seen.has(name)||role&&role!==match[1])throw Error('Wrong or duplicate texture name')
    role=match[1];seen.add(name)
    entries.push({role,kind:match[2] as MapKind,bytes:new Uint8Array(input.slice(start,end))})
    if(entries.length>3)throw Error('Too many textures')
    at=end
  }
  if(entries.length!==3||new Set(entries.map(e=>e.kind)).size!==3)throw Error('Each material needs 3 PBR maps')
  return entries
}
export function verifiedHostedAsset(url:string|null,bytes:number,sha256:string):boolean{
  return typeof url==='string'&&url.startsWith('/experiments/rapper-v6/assets/')&&
    Number.isSafeInteger(bytes)&&bytes>4096&&/^[a-f0-9]{64}$/.test(sha256)
}