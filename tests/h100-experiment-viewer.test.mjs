/** Offline publication-contract fixtures; no actual robot/model/8K evidence. */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { cameraFrame, inspectEmbeddedGlb, readVerifiedAsset, validateAsset, validateManifest }
  from '../public/h100-print-experiment/experiment-viewer.js';

const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const asset = (path, bytes = 100, sha256 = 'a'.repeat(64)) => ({ path: `assets/${path}`, bytes, sha256 });
const unknownTopology = () => ({ status: 'UNKNOWN', componentCount: null, boundaryEdges: null });
const publicBase = new URL('https://worldifact.test/h100-print-experiment/');

function chunkedAsset(filename, buffers) {
  const complete = Buffer.concat(buffers);
  return { filename, bytes: complete.length, sha256: hash(complete),
    parts: buffers.map((bytes, index) => ({ path: `assets/${filename}.part-${String(index).padStart(4, '0')}`,
      bytes: bytes.length, sha256: hash(bytes) })) };
}

function publicationFixture() {
  return {
    schemaVersion: 1, id: 'offline-test-only', title: 'Offline fixture',
    summary: 'Synthetic publication metadata for an offline contract test.',
    publishedAt: '2026-10-17T12:00:00Z',
    profile: { process: 'FDM', material: 'PLA', heightMm: 200 },
    approvals: { printReady: false, supplierAccepted: false, visualAccepted: false,
      slicerVerified: false, physicalPrintVerified: false },
    models: {
      game: { asset: asset('game-fixture.glb'), triangles: 1, dimensionsMm: [20, 200, 20],
        topology: { status: 'FAIL', componentCount: 1, boundaryEdges: 3 },
        texture: { width: null, height: null, sizeVerified: false, origin: 'UNKNOWN' } },
      make: { status: 'REFUSED', reason: 'Offline refusal fixture; no manufacturing result.',
        asset: null, downloads: null, triangles: null, dimensionsMm: null,
        topology: unknownTopology(), thickness: { status: 'UNKNOWN', minimumSampledMm: null } },
    },
    renders: ['front', 'side', 'back', 'three_quarter'].map(view => ({ view, pbr: asset(`pbr_${view}-fixture.png`) })),
    notes: ['This test fixture is not a published experiment.'],
  };
}

function withMake(value) {
  value.models.make = { status: 'REVIEW_REQUIRED', reason: 'Closed topology is not print approval.',
    asset: asset('make-fixture.glb'), downloads: { stl: asset('make-fixture.stl'),
      threeMf: asset('make-fixture.3mf'), blend: asset('make-fixture.blend') },
    triangles: 4, dimensionsMm: [20, 200, 20], topology: { status: 'PASS', componentCount: 1, boundaryEdges: 0 },
    thickness: { status: 'UNKNOWN', minimumSampledMm: 2.1 } };
  return value;
}

function glbFixture(change = () => {}) {
  const binary = Buffer.alloc(44);
  [0, 0, 0, 1, 0, 0, 0, 1, 1].forEach((value, index) => binary.writeFloatLE(value, index * 4));
  [0, 1, 2].forEach((value, index) => binary.writeUInt16LE(value, 36 + index * 2));
  const document = {
    asset: { version: '2.0', generator: 'OFFLINE_PUBLIC_VIEWER_FIXTURE' },
    buffers: [{ byteLength: binary.length }],
    bufferViews: [{ buffer: 0, byteOffset: 0, byteLength: 36 }, { buffer: 0, byteOffset: 36, byteLength: 6 }],
    accessors: [{ bufferView: 0, componentType: 5126, count: 3, type: 'VEC3' },
      { bufferView: 1, componentType: 5123, count: 3, type: 'SCALAR' }],
    meshes: [{ primitives: [{ attributes: { POSITION: 0 }, indices: 1 }] }],
    nodes: [{ mesh: 0 }], scenes: [{ nodes: [0] }], scene: 0,
  };
  change(document, binary);
  const text = Buffer.from(JSON.stringify(document));
  const json = Buffer.concat([text, Buffer.alloc((4 - text.length % 4) % 4, 32)]);
  const container = Buffer.alloc(28 + json.length + binary.length);
  container.writeUInt32LE(0x46546c67, 0);
  container.writeUInt32LE(2, 4);
  container.writeUInt32LE(container.length, 8);
  container.writeUInt32LE(json.length, 12);
  container.writeUInt32LE(0x4e4f534a, 16);
  json.copy(container, 20);
  container.writeUInt32LE(binary.length, 20 + json.length);
  container.writeUInt32LE(0x004e4942, 24 + json.length);
  binary.copy(container, 28 + json.length);
  return container;
}

test('publication accepts honest GAME-only or a complete separately reviewed MAKE group', () => {
  const gameOnly = publicationFixture();
  assert.equal(validateManifest(gameOnly), gameOnly);
  assert.equal(validateManifest(withMake(publicationFixture())).models.make.status, 'REVIEW_REQUIRED');
  const partial = withMake(publicationFixture());
  delete partial.models.make.downloads.threeMf;
  assert.throws(() => validateManifest(partial));
  const refusedFiles = withMake(publicationFixture());
  refusedFiles.models.make.status = 'REFUSED';
  assert.throws(() => validateManifest(refusedFiles), /refused MAKE/);
});

test('publication cannot upgrade topology to supplier, visual, slicer or print approval', () => {
  for (const flag of Object.keys(publicationFixture().approvals)) {
    const value = publicationFixture();
    value.approvals[flag] = true;
    assert.throws(() => validateManifest(value), /approval/);
  }
  const contradictory = withMake(publicationFixture());
  contradictory.models.make.topology.componentCount = 2;
  assert.throws(() => validateManifest(contradictory));
  const unknownAtlas = publicationFixture();
  unknownAtlas.models.game.texture.sizeVerified = true;
  assert.throws(() => validateManifest(unknownAtlas));
});

test('public roles reject private sources, path escapes, signed URLs and wrong formats', () => {
  for (const path of ['../source.blend', 'assets/source.blend', 'assets/game-original.glb',
    'assets/game-source.glb', 'assets/game.glb?token=private', 'assets/game.glb#private',
    'assets/%2e%2e/game.glb', 'assets\\game.glb', 'https://other.test/game.glb',
    '//other.test/game.glb', 'assets/game.fooglb', 'assets/game.json']) {
    assert.throws(() => validateAsset({ path, bytes: 100, sha256: 'a'.repeat(64) }, 'game'), path);
  }
  const value = publicationFixture();
  value.privateSource = { uri: 'private' };
  assert.throws(() => validateManifest(value));
});

test('authentic render records require four unique views and either four clay views or none', () => {
  const duplicate = publicationFixture();
  duplicate.renders[0].view = 'side';
  assert.throws(() => validateManifest(duplicate));
  const partial = publicationFixture();
  partial.renders[0].clay = asset('clay_front.png');
  assert.throws(() => validateManifest(partial));
  const complete = publicationFixture();
  complete.renders.forEach(render => { render.clay = asset(`clay_${render.view}.png`); });
  assert.equal(validateManifest(complete), complete);
});

test('large asset records require bounded ordered parts and preserve public role restrictions', () => {
  const direct = asset('game-fixture.glb', 20 * 1024 * 1024);
  assert.equal(validateAsset({ ...direct, filename: 'game-fixture.glb' }, 'game').bytes, direct.bytes);
  assert.throws(() => validateAsset({ ...direct, bytes: direct.bytes + 1 }, 'game'), /verified parts/);
  assert.throws(() => validateAsset({ ...direct, filename: 'game-different.glb' }, 'game'), /outside/);
  const record = chunkedAsset('game-fixture.glb', [Buffer.from('first'), Buffer.from('second')]);
  const publication = publicationFixture();
  publication.models.game.asset = record;
  assert.equal(validateManifest(publication), publication);
  for (const change of [
    item => { item.path = 'assets/game-fixture.glb'; },
    item => { item.bytes++; },
    item => { item.parts.reverse(); },
    item => { item.parts[1].path = item.parts[0].path; },
    item => { item.parts[0].path = 'assets/../source.blend'; },
    item => { item.parts[1].path += '?token=private'; },
    item => { item.parts[0].bytes = 20 * 1024 * 1024 + 1; },
    item => { item.parts.pop(); },
    item => { item.parts[0].sha256 = ''; },
  ]) {
    const invalid = structuredClone(record);
    change(invalid);
    assert.throws(() => validateAsset(invalid, 'game'));
  }
  assert.throws(() => validateAsset(chunkedAsset('game-source.glb', [Buffer.from('a'), Buffer.from('b')]), 'game'), /Private/);
  assert.throws(() => validateAsset(chunkedAsset('pbr_front.png', [Buffer.from('a'), Buffer.from('b')]), 'pbr'), /single public/);
  const maximum = { filename: 'game-fixture.glb', bytes: 512 * 1024 * 1024, sha256: 'a'.repeat(64),
    parts: Array.from({ length: 26 }, (_, index) => ({ path: `assets/game-fixture.glb.part-${String(index).padStart(4, '0')}`,
      bytes: (index === 25 ? 12 : 20) * 1024 * 1024, sha256: 'a'.repeat(64) })) };
  assert.equal(validateAsset(maximum, 'game'), maximum);
  assert.throws(() => validateAsset({ ...maximum, bytes: maximum.bytes + 1 }, 'game'));
  const tooMany = chunkedAsset('game-fixture.glb', Array.from({ length: 33 }, () => Buffer.from('a')));
  assert.throws(() => validateAsset(tooMany, 'game'));
});

test('asset fetch verifies actual size and SHA with no credentials or redirects', async () => {
  const bytes = Buffer.from('ACTUAL_OFFLINE_FILE_BYTES');
  const input = asset('game-fixture.glb', bytes.length, hash(bytes));
  let observed;
  const output = await readVerifiedAsset(input, { base: new URL('https://worldifact.test/h100-print-experiment/'),
    fetcher: async (url, options) => {
      observed = { url: String(url), options };
      return new Response(bytes, { headers: { 'content-length': String(bytes.length) } });
    } });
  assert.deepEqual(Buffer.from(output), bytes);
  assert.equal(observed.url, 'https://worldifact.test/h100-print-experiment/assets/game-fixture.glb');
  assert.equal(observed.options.credentials, 'omit');
  assert.equal(observed.options.redirect, 'error');
  assert.equal(observed.options.method, 'GET');
});

test('chunked download verifies parts, assembles original GLB bytes and reports total progress', async () => {
  const original = glbFixture();
  const buffers = [original.subarray(0, 100), original.subarray(100, 300), original.subarray(300)];
  const input = chunkedAsset('game-fixture.glb', buffers);
  const calls = [];
  const progress = [];
  const output = await readVerifiedAsset(input, { base: publicBase, onProgress: value => progress.push(value),
    fetcher: async (url, options) => {
      const index = calls.length;
      calls.push(String(url));
      assert.equal(String(url), `${publicBase}${input.parts[index].path}`);
      assert.equal(options.credentials, 'omit');
      assert.equal(options.redirect, 'error');
      return new Response(buffers[index], { headers: { 'content-length': String(buffers[index].length) } });
    } });
  assert.equal(calls.length, 3);
  assert.deepEqual(Buffer.from(output), original);
  assert.equal(hash(output), input.sha256);
  assert.equal(inspectEmbeddedGlb(output).triangles, 1);
  assert.equal(progress.at(-1), 1);
  assert.ok(progress.every((value, index) => value > 0 && value <= 1 && (index === 0 || value >= progress[index - 1])));
});

test('changed part hashes stop further downloads and correct parts still require a correct whole hash', async () => {
  const buffers = [Buffer.from('first'), Buffer.from('second')];
  const input = chunkedAsset('game-fixture.glb', buffers);
  let requests = 0;
  await assert.rejects(readVerifiedAsset(input, { base: publicBase, fetcher: async () => {
    requests++;
    return new Response(Buffer.from('wrong'));
  } }), /fingerprint/);
  assert.equal(requests, 1);
  requests = 0;
  await assert.rejects(readVerifiedAsset({ ...input, sha256: '0'.repeat(64) }, { base: publicBase,
    fetcher: async () => new Response(buffers[requests++]) }), /fingerprint/);
  assert.equal(requests, 2);
  requests = 0;
  const invalid = structuredClone(input);
  invalid.parts[1].path = 'https://private.test/source.bin';
  await assert.rejects(readVerifiedAsset(invalid, { base: publicBase, fetcher: async () => { requests++; } }));
  assert.equal(requests, 0);
});

test('canceling a chunked load never requests the next part or returns partial bytes', async () => {
  const buffers = [Buffer.from('first'), Buffer.from('second')];
  const input = chunkedAsset('game-fixture.glb', buffers);
  const controller = new AbortController();
  let requests = 0;
  await assert.rejects(readVerifiedAsset(input, { base: publicBase, signal: controller.signal,
    onProgress: () => controller.abort(), fetcher: async () => new Response(buffers[requests++]) }), { name: 'AbortError' });
  assert.equal(requests, 1);
  requests = 0;
  await assert.rejects(readVerifiedAsset(input, { base: publicBase, signal: controller.signal,
    fetcher: async () => { requests++; } }), { name: 'AbortError' });
  assert.equal(requests, 0);
});

test('oversized, incomplete, redirected and changed assets are never accepted', async () => {
  const input = asset('game-fixture.glb', 3, hash(Buffer.from('abc')));
  const options = { base: new URL('https://worldifact.test/h100-print-experiment/') };
  for (const bytes of ['abcd', 'ab', 'xyz']) {
    await assert.rejects(readVerifiedAsset(input, { ...options, fetcher: async () => new Response(bytes) }));
  }
  const redirected = new Response('abc');
  Object.defineProperty(redirected, 'redirected', { value: true });
  await assert.rejects(readVerifiedAsset(input, { ...options, fetcher: async () => redirected }));
  let requests = 0;
  await assert.rejects(readVerifiedAsset({ ...input, path: 'assets/%2fprivate' }, {
    ...options, fetcher: async () => { requests++; return new Response('abc'); } }));
  assert.equal(requests, 0);
});

test('canceling an asset load prevents a successfully fetched file from being accepted', async () => {
  const controller = new AbortController();
  const input = asset('game-fixture.glb', 3, hash(Buffer.from('abc')));
  await assert.rejects(readVerifiedAsset(input, { base: new URL('https://worldifact.test/h100-print-experiment/'),
    signal: controller.signal, fetcher: async () => { controller.abort(); return new Response('abc'); } }),
  { name: 'AbortError' });
});

test('real GLB container fixture is counted without manufacturing approval', () => {
  assert.deepEqual(inspectEmbeddedGlb(glbFixture()), { triangles: 1, largestTexture: [0, 0], imageCount: 0 });
  const wrongLength = glbFixture();
  wrongLength.writeUInt32LE(wrongLength.length - 4, 8);
  assert.throws(() => inspectEmbeddedGlb(wrongLength), /container/);
  assert.throws(() => inspectEmbeddedGlb(glbFixture(document => { document.buffers[0].uri = 'https://private.test/source.bin'; })), /URI/);
  assert.throws(() => inspectEmbeddedGlb(glbFixture(document => { document.images = [{ uri: 'data:image/png;base64,AA==' }]; })), /URI/);
});

test('GLB accessor and scene amplification are rejected before loader allocation', () => {
  assert.throws(() => inspectEmbeddedGlb(glbFixture(document => { document.accessors[0].count = 6_000_000; })), /accessor/);
  assert.throws(() => inspectEmbeddedGlb(glbFixture(document => { document.nodes[0].children = [0]; })), /cyclic/);
  for (const extension of ['EXT_mesh_gpu_instancing', 'KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_texture_basisu']) {
    assert.throws(() => inspectEmbeddedGlb(glbFixture(document => { document.nodes[0].extensions = { [extension]: {} }; })), /unsupported/);
  }
  assert.throws(() => inspectEmbeddedGlb(glbFixture(document => { document.scenes.push({ nodes: [0] }); })), /one model scene/);
});

test('portrait camera frame fits the full bounding sphere and preserves positive clipping ranges', () => {
  const portrait = cameraFrame([.1, .2, .1], .65);
  const landscape = cameraFrame([.1, .2, .1], 2);
  assert.ok(portrait.distance > landscape.distance);
  const vertical = 38 * Math.PI / 360;
  const horizontal = Math.atan(Math.tan(vertical) * .65);
  assert.ok(portrait.distance * Math.sin(horizontal) > portrait.radius);
  assert.ok(portrait.near > 0 && portrait.minDistance > portrait.radius && portrait.far > portrait.maxDistance);
  assert.throws(() => cameraFrame([0, .2, .1], .65));
  assert.throws(() => cameraFrame([.1, .2, .1], 0));
});

test('standalone page uses the existing local runtime and includes keyboard and non-WebGL alternatives', async () => {
  const html = await readFile(new URL('../public/h100-print-experiment/index.html', import.meta.url), 'utf8');
  assert.ok(html.indexOf('type="importmap"') < html.indexOf('type="module"'));
  assert.match(html, /"three":"\/apps\/iss\/vendor\/build\/three\.module\.js"/);
  assert.doesNotMatch(html, /(?:src|href)="https?:\/\//);
  assert.match(html, /id="interaction-help"/);
  assert.match(html, /data-action="zoom-in"/);
  assert.match(html, /id="render-grid"/);
  assert.match(html, /Print approval/);
  assert.match(html, /Not approved/);
});
