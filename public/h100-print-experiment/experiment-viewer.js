/** Public derivatives only. This page performs no generation or authenticated requests.
 * Manifest v1 is authored from actual publication evidence; no fallback model is supplied.
 * The runtime comes from the existing, hash-pinned, same-origin ISS vendor package.
 */
const MAX_MODEL_BYTES = 512 * 1024 * 1024;
const MAX_ASSET_PART_BYTES = 20 * 1024 * 1024;
const MAX_ASSET_PARTS = 32;
const MAX_RENDER_BYTES = 16 * 1024 * 1024;
const MAX_MANIFEST_BYTES = 64 * 1024;
const VIEWS = ['three_quarter', 'front', 'side', 'back'];
const VIEW_LABELS = { three_quarter: 'Three-quarter', front: 'Front', side: 'Side', back: 'Back' };
const APPROVALS = ['printReady', 'supplierAccepted', 'visualAccepted', 'slicerVerified', 'physicalPrintVerified'];
const BASE = new URL('./', import.meta.url);

function requireValue(condition, message = 'The publication record is invalid.') {
  if (!condition) throw new Error(message);
}

function objectKeys(value, required, optional = []) {
  requireValue(value && typeof value === 'object' && !Array.isArray(value));
  requireValue(required.every(key => Object.hasOwn(value, key)));
  requireValue(Object.keys(value).every(key => required.includes(key) || optional.includes(key)));
}

function integer(value, minimum, maximum) {
  requireValue(Number.isSafeInteger(value) && value >= minimum && value <= maximum);
  return value;
}

function finite(value, minimum, maximum) {
  requireValue(typeof value === 'number' && Number.isFinite(value) && value >= minimum && value <= maximum);
  return value;
}

function plainText(value, maximum, allowEmpty = false) {
  requireValue(typeof value === 'string' && value.length <= maximum && (allowEmpty || value.trim().length > 0));
  requireValue(Array.from(value).every(character => {
    const code = character.charCodeAt(0);
    return code >= 32 || code === 9 || code === 10 || code === 13;
  }));
  return value;
}

const ASSET_FORMATS = {
  game: /^game(?:[-.][a-z0-9_-]+)*\.glb$/u,
  make: /^make(?:[-.][a-z0-9_-]+)*\.glb$/u,
  stl: /^make(?:[-.][a-z0-9_-]+)*\.stl$/u,
  threeMf: /^make(?:[-.][a-z0-9_-]+)*\.3mf$/u,
  blend: /^make(?:[-.][a-z0-9_-]+)*\.blend$/u,
  pbr: /^pbr_[a-z0-9_-]+\.(png|jpe?g)$/u,
  clay: /^clay_[a-z0-9_-]+\.(png|jpe?g)$/u,
};

function assetFilename(asset) {
  return asset.filename ?? asset.path?.slice('assets/'.length);
}

function fingerprint(value) {
  requireValue(typeof value === 'string' && /^[a-f0-9]{64}$/u.test(value));
}

function publicAssetName(name) {
  requireValue(typeof name === 'string' && /^[a-z0-9][a-z0-9._-]{0,150}$/u.test(name),
    'The asset path is outside this public experiment.');
  requireValue(!name.includes('..') && !/(?:^|[-_.])(original|source|decoder|reference|astra|planner|receipt|engine)(?:[-_.]|$)/u.test(name),
    'Private source files are not public experiment assets.');
}

/** Direct files fit the static host; larger derivatives use ordered, individually hashed parts. */
export function validateAsset(value, role) {
  requireValue(value && typeof value === 'object' && !Array.isArray(value));
  const chunked = Object.hasOwn(value, 'parts');
  if (chunked) objectKeys(value, ['filename', 'bytes', 'sha256', 'parts']);
  else objectKeys(value, ['path', 'bytes', 'sha256'], ['filename']);
  const name = assetFilename(value);
  publicAssetName(name);
  requireValue(ASSET_FORMATS[role]?.test(name), 'The publication contains an unsupported asset role.');
  fingerprint(value.sha256);
  integer(value.bytes, 1, role === 'pbr' || role === 'clay' ? MAX_RENDER_BYTES : MAX_MODEL_BYTES);
  if (chunked) {
    requireValue(role !== 'pbr' && role !== 'clay', 'Saved render images must be single public files.');
    requireValue(Array.isArray(value.parts) && value.parts.length >= 2 && value.parts.length <= MAX_ASSET_PARTS);
    let total = 0;
    value.parts.forEach((part, index) => {
      objectKeys(part, ['path', 'bytes', 'sha256']);
      requireValue(part.path === `assets/${name}.part-${String(index).padStart(4, '0')}`,
        'The published file parts must be complete, ordered, and local.');
      integer(part.bytes, 1, MAX_ASSET_PART_BYTES);
      fingerprint(part.sha256);
      total += part.bytes;
    });
    requireValue(total === value.bytes, 'The published file parts do not match its total size.');
  } else {
    requireValue(value.path === `assets/${name}`, 'The asset path is outside this public experiment.');
    requireValue(value.bytes <= MAX_ASSET_PART_BYTES, 'Large published files must use verified parts.');
  }
  return value;
}

function topology(value) {
  objectKeys(value, ['status', 'componentCount', 'boundaryEdges']);
  requireValue(['PASS', 'FAIL', 'UNKNOWN'].includes(value.status));
  for (const key of ['componentCount', 'boundaryEdges']) {
    if (value[key] !== null) integer(value[key], 0, 6_000_000);
  }
  if (value.status === 'PASS') requireValue(value.componentCount === 1 && value.boundaryEdges === 0);
}

function dimensions(value) {
  requireValue(Array.isArray(value) && value.length === 3);
  value.forEach(number => finite(number, 0.00001, 10_000));
}

export function validateManifest(value) {
  objectKeys(value, ['schemaVersion', 'id', 'title', 'summary', 'publishedAt', 'profile', 'approvals', 'models', 'renders', 'notes']);
  requireValue(value.schemaVersion === 1 && /^[a-z0-9][a-z0-9-]{0,79}$/u.test(value.id));
  plainText(value.title, 100);
  plainText(value.summary, 500);
  requireValue(typeof value.publishedAt === 'string' && /^\d{4}-\d{2}-\d{2}T/u.test(value.publishedAt)
    && Number.isFinite(Date.parse(value.publishedAt)));
  objectKeys(value.profile, ['process', 'material', 'heightMm']);
  requireValue(value.profile.process === 'FDM' && value.profile.material === 'PLA' && value.profile.heightMm === 200);
  objectKeys(value.approvals, APPROVALS);
  requireValue(APPROVALS.every(key => value.approvals[key] === false), 'This experiment cannot declare manufacturing or visual approval.');
  objectKeys(value.models, ['game', 'make']);
  const { game, make } = value.models;
  objectKeys(game, ['asset', 'triangles', 'dimensionsMm', 'topology', 'texture']);
  validateAsset(game.asset, 'game');
  integer(game.triangles, 1, 2_000_000);
  dimensions(game.dimensionsMm);
  topology(game.topology);
  objectKeys(game.texture, ['width', 'height', 'sizeVerified', 'origin']);
  requireValue(typeof game.texture.sizeVerified === 'boolean' && ['NATIVE_BAKE', 'UPSCALED', 'UNKNOWN'].includes(game.texture.origin));
  for (const key of ['width', 'height']) {
    if (game.texture[key] !== null) integer(game.texture[key], 1, 16_384);
  }
  if (game.texture.sizeVerified) requireValue(game.texture.width !== null && game.texture.height !== null);
  objectKeys(make, ['status', 'reason', 'asset', 'downloads', 'triangles', 'dimensionsMm', 'topology', 'thickness']);
  requireValue(['REFUSED', 'REVIEW_REQUIRED'].includes(make.status));
  plainText(make.reason, 600);
  topology(make.topology);
  objectKeys(make.thickness, ['status', 'minimumSampledMm']);
  requireValue(['FAIL_SAMPLED', 'UNKNOWN'].includes(make.thickness.status));
  if (make.thickness.minimumSampledMm !== null) finite(make.thickness.minimumSampledMm, 0, 10_000);
  if (make.status === 'REFUSED') {
    requireValue(['asset', 'downloads', 'triangles', 'dimensionsMm'].every(key => make[key] === null),
      'A refused MAKE candidate cannot publish manufacturing files.');
  } else {
    validateAsset(make.asset, 'make');
    objectKeys(make.downloads, ['stl', 'threeMf', 'blend']);
    for (const role of ['stl', 'threeMf', 'blend']) validateAsset(make.downloads[role], role);
    integer(make.triangles, 1, 2_000_000);
    dimensions(make.dimensionsMm);
    requireValue(make.topology.status === 'PASS', 'MAKE requires a passed topology screen and further print review.');
  }
  requireValue(Array.isArray(value.renders) && value.renders.length === 4);
  requireValue(new Set(value.renders.map(view => view.view)).size === 4);
  for (const render of value.renders) {
    objectKeys(render, ['view', 'pbr'], ['clay']);
    requireValue(VIEWS.includes(render.view));
    validateAsset(render.pbr, 'pbr');
    if (render.clay) validateAsset(render.clay, 'clay');
  }
  const clayCount = value.renders.filter(render => render.clay).length;
  requireValue(clayCount === 0 || clayCount === 4);
  const assets = [game.asset, ...value.renders.flatMap(render => [render.pbr, ...(render.clay ? [render.clay] : [])]),
    ...(make.asset ? [make.asset, ...Object.values(make.downloads)] : [])];
  const paths = assets.flatMap(asset => asset.parts ? asset.parts.map(part => part.path) : [asset.path]);
  requireValue(new Set(assets.map(assetFilename)).size === assets.length && new Set(paths).size === paths.length,
    'Published asset roles must have distinct files.');
  requireValue(Array.isArray(value.notes) && value.notes.length <= 6);
  value.notes.forEach(note => plainText(note, 500));
  return value;
}

async function readBounded(response, maximum, expected, signal, onProgress) {
  requireValue(response.ok && response.body && !response.redirected, 'The published file is temporarily unavailable.');
  const advertised = response.headers.get('content-length');
  if (advertised !== null && !response.headers.get('content-encoding')) {
    const length = Number(advertised);
    requireValue(Number.isSafeInteger(length) && length >= 0 && length <= maximum, 'The published file exceeds its size limit.');
    if (expected !== null) requireValue(length === expected, 'The published file size has changed.');
  }
  const reader = response.body.getReader();
  const chunks = [];
  let size = 0;
  try {
    for (;;) {
      if (signal.aborted) throw new DOMException('Canceled', 'AbortError');
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      requireValue(size <= maximum && (expected === null || size <= expected), 'The published file exceeds its verified size.');
      chunks.push(value);
      if (onProgress && expected) onProgress(size / expected);
    }
    requireValue(expected === null || size === expected, 'The published file download is incomplete.');
    const bytes = new Uint8Array(size);
    let offset = 0;
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
    return bytes;
  } catch (error) {
    await reader.cancel().catch(() => {});
    throw error;
  } finally {
    reader.releaseLock();
  }
}

async function boundedFetch(url, maximum, expected, { signal, onProgress, fetcher = fetch, timeoutMs = 180_000 } = {}) {
  const controller = new AbortController();
  const cancel = () => controller.abort();
  signal?.addEventListener('abort', cancel, { once: true });
  const timer = setTimeout(cancel, timeoutMs);
  try {
    if (signal?.aborted) cancel();
    const response = await fetcher(url, { method: 'GET', credentials: 'omit', redirect: 'error',
      signal: controller.signal, cache: 'no-store' });
    return await readBounded(response, maximum, expected, controller.signal, onProgress);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', cancel);
  }
}

async function verifyFingerprint(bytes, expected, signal) {
  if (signal?.aborted) throw new DOMException('Canceled', 'AbortError');
  const actual = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), value => value.toString(16).padStart(2, '0')).join('');
  if (signal?.aborted) throw new DOMException('Canceled', 'AbortError');
  requireValue(actual === expected, 'The published file fingerprint does not match.');
}

export async function readVerifiedAsset(asset, { base = BASE, signal, onProgress, fetcher = fetch } = {}) {
  const name = asset && assetFilename(asset);
  const role = Object.keys(ASSET_FORMATS).find(key => ASSET_FORMATS[key].test(name));
  validateAsset(asset, role);
  requireValue(globalThis.crypto?.subtle, 'This browser cannot verify published file fingerprints.');
  const parent = new URL('./', base);
  requireValue(['https:', 'http:'].includes(parent.protocol) && !parent.username && !parent.password,
    'The asset is outside this public experiment.');
  const entries = asset.parts ?? [asset];
  const urls = entries.map(part => {
    const url = new URL(part.path, parent);
    requireValue(url.origin === parent.origin && url.pathname === parent.pathname + part.path
      && !url.search && !url.hash && !url.username && !url.password, 'The asset is outside this public experiment.');
    return url;
  });
  const controller = new AbortController();
  const cancel = () => controller.abort();
  signal?.addEventListener('abort', cancel, { once: true });
  // One deadline includes every part; canceled loads never begin another request.
  const timer = setTimeout(cancel, 300_000);
  try {
    if (signal?.aborted) cancel();
    if (controller.signal.aborted) throw new DOMException('Canceled', 'AbortError');
    if (!asset.parts) {
      const bytes = await boundedFetch(urls[0], asset.bytes, asset.bytes, { signal: controller.signal, onProgress, fetcher });
      await verifyFingerprint(bytes, asset.sha256, controller.signal);
      return bytes;
    }
    // Parts are sequential. Only a single bounded part and the assembled output are retained here.
    // Browser parsing, SHA-256 and GPU decoding still need additional device memory.
    const bytes = new Uint8Array(asset.bytes);
    let offset = 0;
    for (let index = 0; index < entries.length; index++) {
      if (controller.signal.aborted) throw new DOMException('Canceled', 'AbortError');
      const part = entries[index];
      const data = await boundedFetch(urls[index], part.bytes, part.bytes, { signal: controller.signal, fetcher,
        onProgress: onProgress ? ratio => onProgress((offset + ratio * part.bytes) / asset.bytes) : undefined });
      await verifyFingerprint(data, part.sha256, controller.signal);
      bytes.set(data, offset);
      offset += data.byteLength;
    }
    await verifyFingerprint(bytes, asset.sha256, controller.signal);
    return bytes;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', cancel);
  }
}

function imageDimensions(bytes, mime) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  if (mime === 'image/png' && bytes.length >= 24 && view.getUint32(0) === 0x89504e47
    && view.getUint32(4) === 0x0d0a1a0a && view.getUint32(12) === 0x49484452) {
    return [view.getUint32(16), view.getUint32(20)];
  }
  if (mime === 'image/jpeg' && bytes.length >= 4 && view.getUint16(0) === 0xffd8) {
    let offset = 2;
    while (offset + 9 <= bytes.length) {
      requireValue(bytes[offset++] === 0xff, 'The embedded image is invalid.');
      while (bytes[offset] === 0xff) offset++;
      const marker = bytes[offset++];
      if (marker === 0xd9 || marker === 0xda) break;
      const length = view.getUint16(offset);
      requireValue(length >= 2 && offset + length <= bytes.length, 'The embedded image is incomplete.');
      if ([0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf].includes(marker)) {
        return [view.getUint16(offset + 5), view.getUint16(offset + 3)];
      }
      offset += length;
    }
  }
  throw new Error('The embedded image format is not supported in this viewer.');
}

export function inspectEmbeddedGlb(input) {
  const bytes = input instanceof Uint8Array ? input : new Uint8Array(input);
  requireValue(bytes.length >= 28 && bytes.length <= MAX_MODEL_BYTES, 'The GLB is outside the preview size limit.');
  const binary = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  requireValue(binary.getUint32(0, true) === 0x46546c67 && binary.getUint32(4, true) === 2
    && binary.getUint32(8, true) === bytes.length, 'The GLB container is invalid.');
  let offset = 12;
  let document;
  let data;
  while (offset < bytes.length) {
    requireValue(offset + 8 <= bytes.length, 'The GLB chunk is incomplete.');
    const length = binary.getUint32(offset, true);
    const kind = binary.getUint32(offset + 4, true);
    offset += 8;
    requireValue(length % 4 === 0 && offset + length <= bytes.length, 'The GLB chunk length is invalid.');
    if (kind === 0x4e4f534a) {
      requireValue(!document && !data && length <= 8 * 1024 * 1024, 'The GLB metadata is outside the preview limit.');
      document = JSON.parse(new TextDecoder().decode(bytes.subarray(offset, offset + length)));
    } else if (kind === 0x004e4942) {
      requireValue(document && !data, 'The GLB binary chunk is invalid.');
      data = bytes.subarray(offset, offset + length);
    } else throw new Error('The GLB contains an unsupported chunk.');
    offset += length;
  }
  requireValue(document?.asset?.version === '2.0' && data && document.buffers?.length === 1, 'A self-contained GLB is required.');
  integer(document.buffers[0].byteLength, Math.max(0, data.length - 3), data.length);
  const stack = [[document, 0]];
  let visited = 0;
  while (stack.length) {
    const [value, depth] = stack.pop();
    requireValue(++visited <= 100_000 && depth <= 64, 'The GLB metadata exceeds the preview complexity limit.');
    if (value && typeof value === 'object') {
      for (const [key, child] of Object.entries(value)) {
        requireValue(key !== 'uri', 'External or data-URI model resources are not permitted.');
        requireValue(!['KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_texture_basisu', 'EXT_mesh_gpu_instancing'].includes(key),
          'This model requires an unsupported geometry or texture decoder.');
        if (child && typeof child === 'object') stack.push([child, depth + 1]);
      }
    }
  }
  requireValue((document.extensionsRequired || []).every(extension =>
    !['KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_texture_basisu', 'EXT_mesh_gpu_instancing'].includes(extension)),
  'This model requires an unsupported decoder.');
  const views = document.bufferViews || [];
  requireValue(views.length <= 8192 && (document.accessors || []).length <= 8192);
  for (const view of views) {
    requireValue(view.buffer === 0);
    integer(view.byteOffset ?? 0, 0, data.length);
    integer(view.byteLength, 0, data.length - (view.byteOffset ?? 0));
  }
  const elementWidths = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT2: 4, MAT3: 9, MAT4: 16 };
  const componentWidths = { 5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4 };
  let expandedAccessorBytes = 0;
  for (const accessor of document.accessors || []) {
    requireValue(!accessor.sparse, 'Sparse model accessors are not supported in this preview.');
    const elements = elementWidths[accessor.type];
    const component = componentWidths[accessor.componentType];
    requireValue(elements && component && (!accessor.type.startsWith('MAT') || accessor.componentType === 5126));
    integer(accessor.count, 1, 6_000_000);
    integer(accessor.bufferView, 0, views.length - 1);
    const view = views[accessor.bufferView];
    const elementSize = elements * component;
    const stride = view.byteStride ?? elementSize;
    integer(stride, elementSize, 252);
    integer(accessor.byteOffset ?? 0, 0, view.byteLength);
    requireValue((accessor.byteOffset ?? 0) + (accessor.count - 1) * stride + elementSize <= view.byteLength,
      'A model accessor exceeds its embedded buffer.');
    expandedAccessorBytes += accessor.count * elementSize;
    requireValue(expandedAccessorBytes <= 512 * 1024 * 1024, 'Expanded model accessors exceed the preview memory limit.');
  }
  const images = document.images || [];
  requireValue(images.length <= 16, 'The model has too many texture images for this preview.');
  let texturePixels = 0;
  let largestTexture = [0, 0];
  for (const image of images) {
    integer(image.bufferView, 0, views.length - 1);
    const view = views[image.bufferView];
    const start = view.byteOffset || 0;
    const dimensions = imageDimensions(data.subarray(start, start + view.byteLength), image.mimeType);
    dimensions.forEach(size => integer(size, 1, 16_384));
    texturePixels += dimensions[0] * dimensions[1];
    requireValue(texturePixels <= 268_435_456, 'The textures exceed this interactive preview’s memory limit. Download the published model instead.');
    if (dimensions[0] * dimensions[1] > largestTexture[0] * largestTexture[1]) largestTexture = dimensions;
  }
  const nodes = document.nodes || [];
  const meshes = document.meshes || [];
  requireValue(nodes.length > 0 && nodes.length <= 4096 && meshes.length > 0 && meshes.length <= 512);
  requireValue(document.scenes?.length === 1 && (document.scene ?? 0) === 0, 'The public preview must contain one model scene.');
  const pending = (document.scenes[0].nodes || []).map(index => [index, 0]);
  const seen = new Set();
  let triangles = 0;
  while (pending.length) {
    const [index, depth] = pending.pop();
    integer(index, 0, nodes.length - 1);
    requireValue(depth <= 64 && !seen.has(index), 'The GLB scene has repeated or cyclic nodes.');
    seen.add(index);
    const node = nodes[index];
    if (node.mesh !== undefined) {
      integer(node.mesh, 0, meshes.length - 1);
      requireValue(Array.isArray(meshes[node.mesh].primitives) && meshes[node.mesh].primitives.length <= 512);
      for (const primitive of meshes[node.mesh].primitives) {
        requireValue((primitive.mode ?? 4) === 4, 'Only triangle geometry is supported.');
        const accessorIndex = primitive.indices ?? primitive.attributes?.POSITION;
        integer(accessorIndex, 0, (document.accessors || []).length - 1);
        const count = integer(document.accessors[accessorIndex].count, 3, 6_000_000);
        requireValue(count % 3 === 0, 'The triangle index count is invalid.');
        triangles += count / 3;
        requireValue(triangles <= 2_000_000, 'The model exceeds the triangle preview limit.');
      }
    }
    for (const child of node.children || []) pending.push([child, depth + 1]);
  }
  requireValue(triangles > 0, 'The GLB contains no previewable triangle geometry.');
  return { triangles, largestTexture, imageCount: images.length };
}

export function cameraFrame(dimensions, aspect, fovDegrees = 38) {
  requireValue(Array.isArray(dimensions) && dimensions.length === 3 && dimensions.every(value => Number.isFinite(value) && value > 0));
  finite(aspect, .1, 10);
  finite(fovDegrees, 10, 100);
  const radius = Math.hypot(...dimensions) / 2;
  const vertical = fovDegrees * Math.PI / 360;
  const horizontal = Math.atan(Math.tan(vertical) * aspect);
  const distance = radius / Math.sin(Math.min(vertical, horizontal)) * 1.12;
  return { radius, distance, minDistance: radius * 1.03, maxDistance: distance * 4,
    near: Math.max(radius / 1000, 0.000001), far: distance * 12 };
}

function formatBytes(value) {
  return value >= 1024 * 1024 ? `${(value / 1024 / 1024).toFixed(1)} MB` : `${Math.ceil(value / 1024)} KB`;
}

function disposeModel(root) {
  const geometries = new Set();
  const materials = new Set();
  const textures = new Set();
  const images = new Set();
  root?.traverse(object => {
    if (object.geometry) geometries.add(object.geometry);
    for (const material of Array.isArray(object.material) ? object.material : object.material ? [object.material] : []) {
      materials.add(material);
      for (const value of Object.values(material)) if (value?.isTexture) textures.add(value);
    }
  });
  for (const texture of textures) {
    if (texture.image) images.add(texture.image);
    texture.dispose();
  }
  for (const image of images) if (typeof image.close === 'function') image.close();
  for (const material of materials) material.dispose();
  for (const geometry of geometries) geometry.dispose();
}

async function createViewport(host, callbacks, isCurrent) {
  const [T, { GLTFLoader }, { RoomEnvironment }] = await Promise.all([
    import('/apps/iss/vendor/build/three.module.js'),
    import('/apps/iss/vendor/examples/jsm/loaders/GLTFLoader.js'),
    import('/apps/iss/vendor/examples/jsm/environments/RoomEnvironment.js'),
  ]);
  if (!isCurrent()) throw new DOMException('Canceled', 'AbortError');
  let renderer;
  try {
    renderer = new T.WebGLRenderer({ antialias: true, alpha: false, powerPreference: 'default' });
  } catch {
    throw new Error('Interactive 3D requires a WebGL 2 context, which is unavailable on this device.');
  }
  renderer.setPixelRatio(Math.min(globalThis.devicePixelRatio || 1, 1.5));
  renderer.setClearColor('#17201d');
  renderer.outputColorSpace = T.SRGBColorSpace;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1;
  const canvas = renderer.domElement;
  canvas.tabIndex = 0;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', 'Interactive model. Drag to rotate; pinch to zoom.');
  canvas.setAttribute('aria-describedby', 'interaction-help');
  host.replaceChildren(canvas);
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(38, 1, .001, 100);
  const target = new T.Vector3();
  scene.add(new T.HemisphereLight(0xf4f4e9, 0x42513b, 1));
  const key = new T.DirectionalLight(0xfff2e2, 2);
  key.position.set(3, 4, 5);
  scene.add(key);
  const fill = new T.DirectionalLight(0xcbdcfa, 1);
  fill.position.set(-4, 2, -3);
  scene.add(fill);
  let environment;
  let model;
  let frame;
  let disposed = false;
  let yaw = Math.PI / 6;
  let pitch = .055;
  let distance = 1;
  let rotating = false;
  let animation = 0;
  let lastTime = 0;
  const pointers = new Map();
  const listeners = [];
  const on = (element, name, listener, options) => {
    element.addEventListener(name, listener, options);
    listeners.push(() => element.removeEventListener(name, listener, options));
  };
  const draw = () => {
    if (disposed || !model || document.hidden) return;
    camera.position.set(target.x + Math.sin(yaw) * Math.cos(pitch) * distance,
      target.y + Math.sin(pitch) * distance, target.z + Math.cos(yaw) * Math.cos(pitch) * distance);
    camera.lookAt(target);
    renderer.render(scene, camera);
  };
  const tick = time => {
    animation = 0;
    if (!rotating || disposed || document.hidden) return;
    yaw += Math.min((time - (lastTime || time)) / 1000, .05) * .18;
    lastTime = time;
    draw();
    animation = requestAnimationFrame(tick);
  };
  const stopRotation = () => {
    rotating = false;
    if (animation) cancelAnimationFrame(animation);
    animation = 0;
    lastTime = 0;
    callbacks.rotation(false);
  };
  const resize = () => {
    if (disposed) return;
    const width = host.clientWidth || 1;
    const height = host.clientHeight || 1;
    const previousAspect = camera.aspect;
    camera.aspect = width / height;
    if (frame && Math.abs(previousAspect - camera.aspect) > .000001) {
      const zoomRatio = distance / frame.distance;
      const fitted = cameraFrame(frame.dimensions, camera.aspect);
      frame = { ...frame, ...fitted };
      distance = Math.min(frame.maxDistance, Math.max(frame.minDistance, frame.distance * zoomRatio));
      camera.near = frame.near;
      camera.far = frame.far;
    }
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    draw();
  };
  const zoom = factor => {
    if (!frame) return;
    distance = Math.min(frame.maxDistance, Math.max(frame.minDistance, distance * factor));
    draw();
  };
  const view = name => {
    if (!frame) return;
    stopRotation();
    yaw = { three_quarter: Math.PI / 6, front: 0, side: Math.PI / 2, back: Math.PI }[name] ?? Math.PI / 6;
    pitch = .055;
    const fitted = cameraFrame(frame.dimensions, camera.aspect);
    distance = fitted.distance;
    frame = { ...frame, ...fitted };
    camera.far = fitted.far;
    camera.updateProjectionMatrix();
    draw();
  };
  const releasePointer = event => {
    pointers.delete(event.pointerId);
    if (canvas.hasPointerCapture(event.pointerId)) canvas.releasePointerCapture(event.pointerId);
  };
  on(canvas, 'pointerdown', event => {
    if (!model || event.button > 0) return;
    stopRotation();
    canvas.focus({ preventScroll: true });
    pointers.set(event.pointerId, [event.clientX, event.clientY]);
    canvas.setPointerCapture(event.pointerId);
  });
  on(canvas, 'pointermove', event => {
    const before = pointers.get(event.pointerId);
    if (!before || !frame) return;
    const previous = [...pointers.values()];
    pointers.set(event.pointerId, [event.clientX, event.clientY]);
    if (pointers.size === 1) {
      yaw -= (event.clientX - before[0]) * .009;
      pitch = Math.max(-1.15, Math.min(1.15, pitch + (event.clientY - before[1]) * .009));
      draw();
    } else if (pointers.size === 2) {
      const current = [...pointers.values()];
      const oldGap = Math.hypot(previous[0][0] - previous[1][0], previous[0][1] - previous[1][1]);
      const newGap = Math.hypot(current[0][0] - current[1][0], current[0][1] - current[1][1]);
      if (oldGap > 4 && newGap > 4) zoom(oldGap / newGap);
    }
  });
  for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) on(canvas, name, releasePointer);
  on(canvas, 'blur', () => pointers.clear());
  on(canvas, 'wheel', event => {
    if (!frame) return;
    event.preventDefault();
    stopRotation();
    zoom(Math.exp(Math.max(-160, Math.min(160, event.deltaY)) * .002));
  }, { passive: false });
  const action = name => {
    if (!model) return;
    if (name !== 'auto-rotate') stopRotation();
    if (name === 'rotate-left') yaw -= Math.PI / 12;
    else if (name === 'rotate-right') yaw += Math.PI / 12;
    else if (name === 'zoom-in') zoom(.8);
    else if (name === 'zoom-out') zoom(1.25);
    else if (name === 'reset') view('three_quarter');
    else if (name === 'auto-rotate') {
      rotating = !rotating;
      callbacks.rotation(rotating);
      if (rotating && !animation) animation = requestAnimationFrame(tick);
      if (!rotating && animation) { cancelAnimationFrame(animation); animation = 0; lastTime = 0; }
    }
    draw();
  };
  on(canvas, 'keydown', event => {
    const actions = { ArrowLeft: 'rotate-left', ArrowRight: 'rotate-right', '+': 'zoom-in', '=': 'zoom-in', '-': 'zoom-out', '0': 'reset' };
    if (actions[event.key]) { event.preventDefault(); action(actions[event.key]); }
    else if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
      event.preventDefault();
      stopRotation();
      pitch = Math.max(-1.15, Math.min(1.15, pitch + (event.key === 'ArrowUp' ? .12 : -.12)));
      draw();
    }
  });
  on(document, 'visibilitychange', () => {
    if (animation) cancelAnimationFrame(animation);
    animation = 0;
    lastTime = 0;
    if (!document.hidden) { draw(); if (rotating) animation = requestAnimationFrame(tick); }
  });
  on(canvas, 'webglcontextlost', event => {
    event.preventDefault();
    stopRotation();
    callbacks.lost();
  });
  const observer = new ResizeObserver(resize);
  observer.observe(host);
  try {
    const room = new RoomEnvironment();
    const generator = new T.PMREMGenerator(renderer);
    try {
      environment = generator.fromScene(room, .04);
      scene.environment = environment.texture;
      scene.environmentIntensity = .6;
    } finally {
      room.dispose();
      generator.dispose();
    }
  } catch {
    // Direct lights still provide an actual material preview without an environment map.
  }
  resize();
  return {
    view,
    action,
    async load(bytes, metadata, label) {
      const manager = new T.LoadingManager();
      const imageBlobUrls = new Set();
      let resourceFailed = false;
      manager.onError = () => { resourceFailed = true; };
      manager.setURLModifier(resource => {
        requireValue(resource.startsWith('blob:'), 'External model resources are blocked.');
        imageBlobUrls.add(resource);
        return resource;
      });
      let gltf;
      try {
        gltf = await new GLTFLoader(manager).parseAsync(bytes.buffer, '');
      } finally {
        // The loader revokes URLs on successful image decoding. Also revoke
        // them if an image or a later parsing stage fails.
        for (const url of imageBlobUrls) URL.revokeObjectURL(url);
      }
      if (disposed) { gltf.scenes.forEach(disposeModel); return false; }
      const loaded = gltf.scene;
      try {
        requireValue(!resourceFailed, 'An embedded model texture could not be decoded.');
        loaded.updateMatrixWorld(true);
        const bounds = new T.Box3().setFromObject(loaded, true);
        const size = bounds.getSize(new T.Vector3());
        const actual = size.toArray();
        actual.forEach((value, index) => requireValue(Number.isFinite(value) && value > 0
          && Math.abs(value * 1000 - metadata.dimensionsMm[index]) <= Math.max(.05, metadata.dimensionsMm[index] * .001),
        'The model dimensions do not match the published record.'));
        frame = { ...cameraFrame(actual, camera.aspect), dimensions: actual };
        bounds.getCenter(target);
        model = loaded;
        scene.add(model);
        camera.near = frame.near;
        camera.far = frame.far;
        canvas.setAttribute('aria-label', `${label}. Drag or use arrow keys to rotate; pinch or use plus and minus to zoom.`);
        resize();
        view('three_quarter');
        return true;
      } catch (error) {
        if (model === loaded) { scene.remove(model); model = undefined; }
        gltf.scenes.forEach(disposeModel);
        throw error;
      }
    },
    maxTextureSize: renderer.capabilities.maxTextureSize,
    dispose() {
      if (disposed) return;
      disposed = true;
      if (animation) cancelAnimationFrame(animation);
      observer.disconnect();
      listeners.forEach(remove => remove());
      pointers.clear();
      disposeModel(model);
      scene.clear();
      environment?.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      canvas.remove();
    },
  };
}

async function startPage() {
  const element = id => document.getElementById(id);
  const publication = element('publication-notice');
  const lifecycle = new AbortController();
  const imageUrls = new Map();
  const imageRequests = new Map();
  let manifest;
  let version = 'game';
  let selectedView = 'three_quarter';
  let style = 'pbr';
  let viewport;
  let pendingViewport;
  let modelAbort;
  let loadToken = 0;
  let imageToken = 0;
  let downloading = false;
  let dead = false;
  const setStatus = message => { element('viewer-status').textContent = message; };
  const setControls = enabled => {
    document.querySelectorAll('[data-action], [data-camera]').forEach(button => { button.disabled = !enabled; });
  };
  const clearViewer = () => {
    loadToken++;
    modelAbort?.abort();
    pendingViewport?.dispose();
    pendingViewport = undefined;
    viewport?.dispose();
    viewport = undefined;
    element('canvas-host').hidden = true;
    element('loading-panel').hidden = true;
    element('auto-rotate').setAttribute('aria-pressed', 'false');
    element('device-note').hidden = true;
    setControls(false);
  };
  const selectedModel = () => manifest.models[version];
  const loadButton = () => {
    const model = selectedModel();
    element('load-model').disabled = !model.asset;
    element('load-panel').hidden = !model.asset;
    element('model-load-size').textContent = model.asset ? `${formatBytes(model.asset.bytes)} · verified before display` : '';
  };
  const imageUrl = asset => {
    if (imageUrls.has(asset.path)) return Promise.resolve(imageUrls.get(asset.path));
    if (imageRequests.has(asset.path)) return imageRequests.get(asset.path);
    const pending = (async () => {
      let url;
      const image = new Image();
      try {
        const bytes = await readVerifiedAsset(asset, { signal: lifecycle.signal });
        const mime = asset.path.endsWith('.png') ? 'image/png' : 'image/jpeg';
        const size = imageDimensions(bytes, mime);
        requireValue(size[0] > 0 && size[1] > 0 && size[0] * size[1] <= 16_777_216, 'The saved render exceeds the image preview limit.');
        url = URL.createObjectURL(new Blob([bytes], { type: mime }));
        image.src = url;
        await image.decode();
        requireValue(image.naturalWidth === size[0] && image.naturalHeight === size[1], 'The saved render dimensions could not be verified.');
        if (dead) throw new DOMException('Canceled', 'AbortError');
        imageUrls.set(asset.path, url);
        return url;
      } catch (error) {
        if (url) URL.revokeObjectURL(url);
        throw error;
      } finally {
        image.src = '';
        imageRequests.delete(asset.path);
      }
    })();
    imageRequests.set(asset.path, pending);
    return pending;
  };
  const poster = async () => {
    const token = ++imageToken;
    if (version !== 'game') {
      element('model-poster').hidden = true;
      element('stage-placeholder').hidden = false;
      element('stage-placeholder').querySelector('p').textContent = selectedModel().asset
        ? 'Open the MAKE geometry to inspect the separate print candidate.'
        : 'MAKE was not exported. Review the assessment for this experiment.';
      return;
    }
    const render = manifest.renders.find(item => item.view === selectedView);
    try {
      const url = await imageUrl(render[style]);
      if (dead || token !== imageToken || version !== 'game' || viewport) return;
      const image = element('model-poster');
      image.src = url;
      image.alt = `${VIEW_LABELS[selectedView]} ${style === 'clay' ? 'clay' : 'textured'} render of the published GAME model`;
      image.hidden = false;
      element('stage-placeholder').hidden = true;
      element('stage-label').textContent = `GAME / ${style === 'clay' ? 'clay' : 'textured'} render`;
      element('stage-view').textContent = VIEW_LABELS[selectedView];
      setStatus('Saved render of the published GAME geometry. Open interactive 3D to rotate and zoom.');
    } catch (error) {
      if (dead || token !== imageToken || version !== 'game' || viewport || pendingViewport) return;
      setStatus(error.message || 'This saved view could not be loaded.');
    }
  };
  const renderCards = async () => {
    const grid = element('render-grid');
    grid.replaceChildren();
    const currentStyle = style;
    for (const view of VIEWS) {
      const render = manifest.renders.find(item => item.view === view);
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'render-card';
      button.setAttribute('aria-pressed', String(view === selectedView));
      button.setAttribute('aria-label', `Show ${VIEW_LABELS[view].toLowerCase()} ${style === 'pbr' ? 'textured' : 'clay'} GAME render`);
      const pending = document.createElement('span');
      pending.className = 'render-image render-image-pending';
      pending.textContent = 'Loading saved view…';
      const label = document.createElement('span');
      label.className = 'render-card-label';
      label.textContent = VIEW_LABELS[view];
      const kind = document.createElement('span');
      kind.textContent = 'GAME';
      label.append(kind);
      button.append(pending, label);
      grid.append(button);
      button.addEventListener('click', () => {
        selectedView = view;
        if (version !== 'game') switchVersion('game');
        else clearViewer();
        loadButton();
        void poster();
        [...grid.children].forEach(card => card.setAttribute('aria-pressed', String(card === button)));
      });
      void imageUrl(render[currentStyle]).then(url => {
        if (!button.isConnected || dead) return;
        const image = document.createElement('img');
        image.className = 'render-image';
        image.alt = '';
        image.decoding = 'async';
        image.src = url;
        pending.replaceWith(image);
      }).catch(() => { if (button.isConnected) pending.textContent = 'Saved view unavailable'; });
    }
  };
  const download = async (asset, button) => {
    if (downloading) return;
    downloading = true;
    const status = element('download-status');
    document.querySelectorAll('.download-button').forEach(item => { item.disabled = true; });
    status.textContent = `Downloading and verifying ${formatBytes(asset.bytes)}…`;
    try {
      const bytes = await readVerifiedAsset(asset, { signal: lifecycle.signal });
      if (dead) return;
      const url = URL.createObjectURL(new Blob([bytes], { type: 'application/octet-stream' }));
      const link = document.createElement('a');
      link.href = url;
      link.download = assetFilename(asset);
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
      status.textContent = 'File size and SHA-256 verified. The download is ready.';
    } catch (error) {
      if (!dead) status.textContent = error.message || 'This file could not be downloaded.';
    } finally {
      downloading = false;
      document.querySelectorAll('.download-button').forEach(item => { item.disabled = false; });
      if (button.isConnected) button.focus({ preventScroll: true });
    }
  };
  const details = () => {
    const model = selectedModel();
    const isGame = version === 'game';
    element('result-title').textContent = isGame ? 'GAME / digital finish' : model.asset ? 'MAKE / print candidate' : 'MAKE / further work';
    element('version-description').textContent = isGame ? 'A textured model for inspecting shape and surface appearance.'
      : model.asset ? 'A separate geometry derivative for print assessment.'
        : 'No MAKE files passed the publication gates for this experiment.';
    element('height-value').textContent = `${manifest.profile.heightMm} mm`;
    element('triangle-value').textContent = model.triangles?.toLocaleString('en-US') ?? 'Not exported';
    element('dimensions-value').textContent = model.dimensionsMm ? `${model.dimensionsMm.map(number => Number(number.toFixed(1))).join(' × ')} mm` : 'Not exported';
    const texture = manifest.models.game.texture;
    element('texture-value').textContent = isGame ? texture.sizeVerified ? `${texture.width} × ${texture.height}` : 'Unverified' : 'See GAME';
    element('texture-origin').textContent = !isGame ? 'Use GAME to inspect the published textured appearance.'
      : texture.sizeVerified ? ({ NATIVE_BAKE: 'Verified atlas dimensions · native bake. Texture size does not establish geometric detail.',
        UPSCALED: 'Verified atlas dimensions · upscaled texture. Upscaling does not establish new surface detail.',
        UNKNOWN: 'Atlas dimensions verified. The origin of its surface detail has not been verified.' }[texture.origin])
        : 'Texture resolution has not been verified for this publication.';
    const badge = element('topology-badge');
    badge.textContent = { PASS: 'Screen passed', FAIL: 'Needs repair', UNKNOWN: 'Not assessed' }[model.topology.status];
    badge.className = `badge ${{ PASS: 'badge-pass', FAIL: 'badge-fail', UNKNOWN: 'badge-neutral' }[model.topology.status]}`;
    const { componentCount, boundaryEdges } = model.topology;
    element('topology-detail').textContent = [componentCount !== null ? `${componentCount.toLocaleString('en-US')} surface component${componentCount === 1 ? '' : 's'}` : null,
      boundaryEdges !== null ? `${boundaryEdges.toLocaleString('en-US')} boundary edges` : null].filter(Boolean).join(' · ') || 'Topology has not been assessed.';
    element('make-state').textContent = manifest.models.make.reason;
    const thickness = manifest.models.make.thickness;
    element('thickness-note').hidden = thickness.minimumSampledMm === null;
    element('thickness-note').textContent = thickness.minimumSampledMm === null ? ''
      : `Smallest sampled wall chord: ${Number(thickness.minimumSampledMm.toFixed(3))} mm. This sample does not certify the thinnest wall or joint.`;
    const downloads = element('downloads');
    downloads.replaceChildren();
    const files = isGame ? [['GAME · GLB', 'Textured digital model', model.asset]]
      : model.asset ? [['MAKE · 3MF', 'Millimeter units', model.downloads.threeMf],
        ['MAKE · STL', 'Millimeter coordinates', model.downloads.stl], ['MAKE · GLB', 'Geometry preview · meters', model.asset],
        ['MAKE · Blender', 'Isolated MAKE scene', model.downloads.blend]] : [];
    for (const [name, description, asset] of files) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'download-button';
      const text = document.createElement('span');
      text.textContent = name;
      const detail = document.createElement('small');
      detail.textContent = `${description} · ${formatBytes(asset.bytes)}`;
      text.append(detail);
      const arrow = document.createElement('span');
      arrow.className = 'download-arrow';
      arrow.textContent = '↓';
      arrow.setAttribute('aria-hidden', 'true');
      button.append(text, arrow);
      button.addEventListener('click', () => void download(asset, button));
      downloads.append(button);
    }
    if (!files.length) {
      const message = document.createElement('p');
      message.className = 'muted';
      message.textContent = 'No MAKE files were published. The GAME model and its saved views remain available.';
      downloads.append(message);
    }
  };
  const switchVersion = next => {
    if (!manifest || next === version) return;
    clearViewer();
    version = next;
    for (const name of ['game', 'make']) {
      element(`${name}-mode`).setAttribute('aria-pressed', String(name === version));
      element(`${name}-mode`).classList.toggle('selected', name === version);
    }
    element('stage-label').textContent = `${version.toUpperCase()} / ${selectedModel().asset ? 'ready to inspect' : 'not exported'}`;
    element('stage-view').textContent = '—';
    setStatus(version === 'make' ? manifest.models.make.reason : 'Choose a saved view or open interactive 3D.');
    details();
    loadButton();
    void poster();
  };
  const openModel = async () => {
    if (!manifest || !selectedModel().asset) return;
    clearViewer();
    const token = loadToken;
    const model = selectedModel();
    modelAbort = new AbortController();
    const signal = modelAbort.signal;
    element('load-panel').hidden = true;
    element('loading-panel').hidden = false;
    element('model-progress').value = 0;
    element('load-percent').textContent = '0%';
    element('load-phase').textContent = 'Preparing 3D viewer…';
    setStatus('Preparing the interactive viewer. The published model is unchanged.');
    let createdViewport;
    try {
      createdViewport = await createViewport(element('canvas-host'), {
        rotation: active => {
          if (token === loadToken && !dead) element('auto-rotate').setAttribute('aria-pressed', String(active));
        },
        lost: () => {
          if (token !== loadToken || dead) return;
          clearViewer();
          loadButton();
          void poster();
          setStatus('The device released its 3D context. Saved views and downloads remain available.');
        },
      }, () => token === loadToken && !dead && !signal.aborted);
      if (token !== loadToken || dead) { createdViewport.dispose(); return; }
      pendingViewport = createdViewport;
      element('load-phase').textContent = 'Downloading model…';
      const bytes = await readVerifiedAsset(model.asset, { signal, onProgress: ratio => {
        if (token !== loadToken) return;
        const progress = Math.floor(ratio * 100);
        element('model-progress').value = progress;
        element('load-percent').textContent = `${progress}%`;
      } });
      const evidence = inspectEmbeddedGlb(bytes);
      requireValue(evidence.triangles === model.triangles, 'The triangle count does not match the publication record.');
      if (version === 'game' && model.texture.sizeVerified) {
        requireValue(evidence.largestTexture[0] === model.texture.width && evidence.largestTexture[1] === model.texture.height,
          'The texture dimensions do not match the publication record.');
      }
      if (token !== loadToken || dead) { createdViewport.dispose(); return; }
      element('load-phase').textContent = 'Preparing geometry and textures…';
      // A visible host supplies the actual camera aspect before fitting; the
      // poster stays above it until the complete validated model is ready.
      element('canvas-host').hidden = false;
      const ready = await createdViewport.load(bytes, model, `${manifest.title} — ${version.toUpperCase()}`);
      if (token !== loadToken || dead || !ready) { createdViewport.dispose(); return; }
      viewport = createdViewport;
      pendingViewport = undefined;
      element('model-poster').hidden = true;
      element('stage-placeholder').hidden = true;
      element('loading-panel').hidden = true;
      element('stage-label').textContent = `${version.toUpperCase()} / interactive 3D`;
      element('stage-view').textContent = 'Drag to explore';
      setControls(true);
      setStatus('Published model loaded. File size, SHA-256, triangle count and dimensions match the publication record.');
      if (evidence.largestTexture.some(size => size > viewport.maxTextureSize)) {
        element('device-note').textContent = `This device displays texture maps at up to ${viewport.maxTextureSize} pixels per side. The download retains the published atlas dimensions.`;
        element('device-note').hidden = false;
      }
    } catch (error) {
      createdViewport?.dispose();
      if (pendingViewport === createdViewport) pendingViewport = undefined;
      if (token !== loadToken || dead) return;
      element('canvas-host').hidden = true;
      element('loading-panel').hidden = true;
      loadButton();
      setStatus(signal.aborted ? 'Loading canceled. Saved views and downloads remain available.'
        : `${error.message || 'Interactive 3D is unavailable on this device.'} Saved views and downloads remain available.`);
    }
  };
  for (const name of ['game', 'make']) element(`${name}-mode`).addEventListener('click', () => switchVersion(name));
  element('load-model').addEventListener('click', () => void openModel());
  element('cancel-load').addEventListener('click', () => {
    clearViewer();
    loadButton();
    setStatus('Loading canceled. Saved views and downloads remain available.');
  });
  document.querySelectorAll('[data-camera]').forEach(button => button.addEventListener('click', () => {
    viewport?.view(button.dataset.camera);
    element('stage-view').textContent = VIEW_LABELS[button.dataset.camera];
  }));
  document.querySelectorAll('[data-action]').forEach(button => button.addEventListener('click', () => viewport?.action(button.dataset.action)));
  document.querySelectorAll('[data-style]').forEach(button => button.addEventListener('click', () => {
    if (!manifest || style === button.dataset.style) return;
    style = button.dataset.style;
    document.querySelectorAll('[data-style]').forEach(item => item.setAttribute('aria-pressed', String(item.dataset.style === style)));
    void renderCards();
    if (version === 'game' && !viewport) void poster();
  }));
  window.addEventListener('pagehide', () => {
    dead = true;
    lifecycle.abort();
    clearViewer();
    for (const url of imageUrls.values()) URL.revokeObjectURL(url);
    imageUrls.clear();
  }, { once: true });
  window.addEventListener('pageshow', event => {
    // A back-forward cache return must not reuse aborted controllers or
    // revoked render URLs from the disposed page session.
    if (event.persisted && dead) window.location.reload();
  });
  try {
    const bytes = await boundedFetch(new URL('manifest.json', BASE), MAX_MANIFEST_BYTES, null,
      { signal: lifecycle.signal, timeoutMs: 20_000 });
    manifest = validateManifest(JSON.parse(new TextDecoder().decode(bytes)));
    if (dead) return;
    element('experiment-title').textContent = manifest.title;
    element('experiment-summary').textContent = manifest.summary;
    document.title = `${manifest.title} — WORLDIFACT`;
    const date = element('published-date');
    date.dateTime = manifest.publishedAt;
    date.textContent = new Date(manifest.publishedAt).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
    publication.hidden = true;
    element('game-mode').disabled = false;
    element('make-mode').disabled = false;
    element('make-mode').querySelector('span').textContent = manifest.models.make.asset ? 'Print candidate' : 'Not exported · review details';
    document.querySelector('[data-style="pbr"]').disabled = false;
    document.querySelector('[data-style="clay"]').disabled = !manifest.renders.every(render => render.clay);
    element('experiment-notes').hidden = manifest.notes.length === 0;
    for (const note of manifest.notes) {
      const item = document.createElement('li');
      item.textContent = note;
      element('notes-list').append(item);
    }
    details();
    loadButton();
    await poster();
    void renderCards();
  } catch {
    if (dead) return;
    publication.classList.add('error');
    publication.textContent = 'This experiment’s publication record is not available yet. The model gallery remains available above.';
    element('stage-placeholder').querySelector('p').textContent = 'No published model has been loaded.';
    setStatus('No model or manufacturing result is inferred while publication is unavailable.');
  }
}

if (typeof document !== 'undefined' && document.getElementById('experiment')) void startPage();
