import {Zip, ZipPassThrough} from './zip.mjs';
import {SHA256} from './sha256.mjs';

const root = new URL('./', import.meta.url);
const text = value => new TextEncoder().encode(value);
const maxZip32 = 0xffffffff;
const chunkBytes = 2 ** 20;

export async function inspectScene(file) {
  if (!(file instanceof Blob) || file.size < 32 || file.size > maxZip32 - chunkBytes)
    throw Error('Choose a GLB that fits in a single ZIP32 entry.');
  const header = new DataView(await file.slice(0,20).arrayBuffer());
  if (header.getUint32(0,true) !== 0x46546c67 || header.getUint32(4,true) !== 2 ||
      header.getUint32(8,true) !== file.size || header.getUint32(16,true) !== 0x4e4f534a)
    throw Error('The file does not have a valid glTF 2.0 binary header.');
  const jsonEnd = 20 + header.getUint32(12,true);
  if (jsonEnd > file.size - 8 || jsonEnd % 4 || jsonEnd > 64*1024*1024 + 20)
    throw Error('Invalid or oversized GLB metadata.');
  const doc = JSON.parse(await file.slice(20,jsonEnd).text(), (key,value) => {
    if (key === 'uri' && (typeof value !== 'string' || !value.startsWith('data:')))
      throw Error('Embed all buffer and image files in the GLB before exporting.');
    return value;
  });
  const bin = new DataView(await file.slice(jsonEnd,jsonEnd+8).arrayBuffer());
  const bytes = bin.getUint32(0,true);
  if (bin.getUint32(4,true) !== 0x004e4942 || bytes % 4 || bytes + jsonEnd + 8 !== file.size ||
      !Array.isArray(doc.buffers) || doc.buffers[0]?.uri !== undefined ||
      !Number.isSafeInteger(doc.buffers[0]?.byteLength) || doc.buffers[0].byteLength < 1 ||
      bytes - doc.buffers[0].byteLength < 0 || bytes - doc.buffers[0].byteLength > 3 ||
      doc.asset?.version !== '2.0' || !Array.isArray(doc.meshes) || !doc.meshes.length ||
      !Array.isArray(doc.scenes) || !doc.scenes.length)
    throw Error('The GLB needs an embedded mesh scene with a complete binary payload.');
  return {meshes:doc.meshes.length, scenes:doc.scenes.length, materials:doc.materials?.length ?? 0};
}
const readme = [
  'WORLDIFACT — Unreal Engine 5 import kit',
  '1. Extract the entire ZIP into a folder. Keep the files together.',
  '2. Open a test project and a level in Unreal Editor with Interchange, glTF support, Python Editor Script Plugin and Editor Scripting Utilities enabled. Save pending work first.',
  '3. Choose Tools > Execute Python Script and select import_worldifact.py. The importer checks the original GLB SHA-256, imports its scene hierarchy into the open level, saves its assets under /Game/WORLDIFACT/Exports and writes import-receipt.json alongside the source.',
  '4. Inspect materials and actors, then save the level yourself. A repeat import uses the existing destination only for verification and never overwrites those assets.',
  'Optional CPU preflight outside Unreal: python3 import_worldifact.py --check',
  'Import support for specific glTF extensions depends on the installed engine. Gameplay, rig retargeting and visual quality require review within the editor.'
].join('\n');
export async function makeUnrealPackage(file, {expectedHash, signal, onProgress} = {}) {
  const info = await inspectScene(file);
  signal?.throwIfAborted();
  const response = await fetch(new URL('import_worldifact.py',root),{signal,credentials:'same-origin'});
  if (!response.ok) throw Error('The Unreal importer could not be downloaded.');
  const importer = new Uint8Array(await response.arrayBuffer());
  if (!new TextDecoder().decode(importer.slice(0,120)).includes('WORLDIFACT Unreal scene import')) throw Error('Invalid importer response.');
  const parts = [];
  const zip = new Zip((error, data) => {
    if (error) throw error;
    parts.push(new Blob([data]));
  });
  const add = (name, data) => {
    const member = new ZipPassThrough(name);
    zip.add(member);
    member.push(data,true);
  };
  const original = new ZipPassThrough('scene.glb');
  zip.add(original);
  const digest = new SHA256();
  for (let offset=0; offset<file.size; offset+=chunkBytes) {
    signal?.throwIfAborted();
    const chunk = new Uint8Array(await file.slice(offset,offset+chunkBytes).arrayBuffer());
    digest.update(chunk);
    original.push(chunk,offset+chunk.length===file.size);
    onProgress?.(offset+chunk.length,file.size);
  }
  signal?.throwIfAborted();
  const sha256 = digest.hex();
  if (expectedHash && sha256 !== expectedHash) throw Error('This model does not match its published SHA-256.');
  add('manifest.json', text(JSON.stringify({schema:'worldifact.unreal.scene/1',source:'scene.glb',bytes:file.size,sha256,...info},null,2)));
  add('import_worldifact.py',importer);
  add('README.txt',text(readme));
  zip.end();
  return {blob:new Blob(parts,{type:'application/zip'}),name:'WORLDIFACT-Unreal-'+sha256.slice(0,12)+'.zip'};
}
