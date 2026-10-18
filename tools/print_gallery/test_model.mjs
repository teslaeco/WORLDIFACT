import assert from 'node:assert/strict';
import { mkdtemp, readFile, writeFile, copyFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import test from 'node:test';
import { createHash } from 'node:crypto';

const tmp = await mkdtemp(join(tmpdir(), 'worldifact-print-model-'));
const core = await readFile(new URL('../../public/h100-print-experiment/experiment-viewer.js', import.meta.url), 'utf8');
await writeFile(join(tmp, 'package.json'), '{"type":"module"}');
await writeFile(join(tmp, 'viewer-core.js'), core.replace('async function createViewport(host, callbacks, isCurrent) {', 'export async function createViewport(host, callbacks, isCurrent) {'));
await copyFile(new URL('./model.js', import.meta.url), join(tmp, 'model.js'));
const { validateModel, readManifest, validateAuditAsset, validateAudit, readAudit } = await import(pathToFileURL(join(tmp, 'model.js')));
test.after(() => rm(tmp, { recursive: true, force: true }));

const sha = 'a'.repeat(64);
const asset = (name, fingerprint = sha) => ({ filename: name, path: 'assets/' + name, bytes: 64, sha256: fingerprint });
function fixture() {
  return { schemaVersion: 1, id: 'robot-test', title: 'Measured geometry', summary: 'Actual derivative with residual cavities.',
    kind: 'MAKE', status: 'REVIEW_REQUIRED', sourceGameUrl: '/robot-front-print-v2/', sourceGameSha256: sha,
    model: asset('make-test.glb'), triangles: 12, dimensionsMm: [100, 200, 60], volumeMm3: 5000,
    topology: { watertight: true, consistentWinding: true, componentCount: 1, boundaryEdges: 0 },
    approvals: { printReady: false, physicalPrintVerified: false, visualAccepted: false, supplierAccepted: false },
    cavityAssessment: { status: 'RESIDUAL_INTERNAL_VOIDS', summary: 'Cavities remain.', method: 'Cross sections.', reviewedAt: '2026-10-19' },
    wall: { status: 'NO_LOW_SAMPLES_NOT_CERTIFICATION', samplesRequested: 12, validHits: 11, missingHits: 1,
      samplesBelowThreshold: 0, thresholdMm: 2.5, minimumSampledMm: 2.6, exhaustive: false },
    slicer: { completed: true, sourceStlSha256: sha, layerChanges: 1000, extrusionMoves: 10000, estimates: ['Provisional estimate'] },
    profile: { process: 'FDM', material: 'PLA', nozzleMm: .4, layerHeightMm: .2, perimeters: 4, infillPercent: 20,
      infillPattern: 'gyroid', supports: true, brimMm: 6, printer: 'PROVISIONAL_GENERIC_NOT_SELECTED_PRINTER' },
    downloads: { stl: asset('make-test.stl'), threeMf: asset('make-test.3mf'), blend: asset('make-test.blend') },
    renders: [{ view: 'three_quarter', asset: asset('clay_three_quarter.png') }], notes: ['No physical print verified.'] };
}

test('actual closed-but-hollow derivative remains explicitly unapproved', () => {
  const m = validateModel(fixture());
  assert.equal(m.cavityAssessment.status, 'RESIDUAL_INTERNAL_VOIDS'); assert.equal(m.approvals.printReady, false);
});
test('approval claims cannot be inferred from a successful slice', () => {
  for (const key of ['printReady', 'physicalPrintVerified', 'visualAccepted', 'supplierAccepted']) {
    const m = fixture(); m.approvals[key] = true; assert.throws(() => validateModel(m));
  }
});
test('a slicer report for another STL is rejected', () => {
  const m = fixture(); m.slicer.sourceStlSha256 = 'b'.repeat(64); assert.throws(() => validateModel(m), /different STL/u);
});
test('cavity omissions and silently upgraded cavity status are rejected', () => {
  const m = fixture(); delete m.cavityAssessment; assert.throws(() => validateModel(m));
  m.cavityAssessment = { ...fixture().cavityAssessment, status: 'PRINT_READY' }; assert.throws(() => validateModel(m));
});
test('wall-probe contradictions cannot appear as passing evidence', () => {
  const m = fixture(); m.wall.minimumSampledMm = 1; assert.throws(() => validateModel(m));
  m.wall.minimumSampledMm = 2.6; m.wall.validHits = 12; assert.throws(() => validateModel(m));
});
test('private URLs, source-file roles and incomplete transport chunks are rejected', () => {
  let m = fixture(); m.sourceGameUrl = '//private.example/'; assert.throws(() => validateModel(m));
  m = fixture(); m.model = asset('source.glb'); assert.throws(() => validateModel(m));
  m = fixture(); m.model = { filename: 'make-test.glb', bytes: 100, sha256: sha,
    parts: [{ path: 'assets/make-test.glb.part-0000', bytes: 50, sha256: sha }, { path: 'assets/make-test.glb.part-0002', bytes: 50, sha256: sha }] };
  assert.throws(() => validateModel(m));
});
test('a JSON record is bounded even without Content-Length', async () => {
  await assert.rejects(readManifest(async () => new Response('x'.repeat(65537), { headers: { 'content-type': 'application/json' } })), /too large/u);
});
test('valid fetched manifests are accepted while HTML fallback pages are rejected', async () => {
  const m = await readManifest(async () => new Response(JSON.stringify(fixture()), { headers: { 'content-type': 'application/json' } }));
  assert.equal(m.id, 'robot-test');
  await assert.rejects(readManifest(async () => new Response('<html>fallback</html>', { headers: { 'content-type': 'text/html' } })), /could not be read/u);
});

test('an actual unsliced export stays viewable without invented MAKE files or slicer evidence', () => {
  const m = { ...fixture(), kind: 'TEST', status: 'UNSLICED', model: asset('game-test.glb'),
    physicalScaleAssigned: false, dimensionsMeaning: 'NOMINAL_VIEWER_EXTENTS_ONLY', renderAppearance: 'neutral',
    volumeMm3: null, topology: { status: 'UNASSESSED' }, wall: null, slicer: null, profile: null,
    downloads: {}, cavityAssessment: { ...fixture().cavityAssessment, status: 'UNASSESSED' } };
  assert.equal(validateModel(m).status, 'UNSLICED');
  m.downloads = { stl: asset('make-test.stl') }; assert.throws(() => validateModel(m), /manufacturing/u);
});

test('a failed geometry test cannot silently claim closed topology or a completed slice', () => {
  const m = { ...fixture(), kind: 'TEST', status: 'FAILED_GEOMETRY', model: asset('game-test.glb'),
    physicalScaleAssigned: false, dimensionsMeaning: 'NOMINAL_VIEWER_EXTENTS_ONLY', renderAppearance: 'neutral',
    volumeMm3: null, topology: { status: 'FAILED' }, wall: null, slicer: null, profile: null,
    downloads: {}, cavityAssessment: { ...fixture().cavityAssessment, status: 'UNASSESSED' } };
  validateModel(m); m.topology = { status: 'PASS' }; assert.throws(() => validateModel(m));
  m.topology = { status: 'FAILED' }; m.slicer = fixture().slicer; assert.throws(() => validateModel(m), /manufacturing/u);
});

function auditFixture() {
  return { schemaVersion: 1, kind: 'PUBLIC_PRINT_AUDIT_SUMMARY', sourceGlbSha256: sha, sourceStlSha256: sha,
    geometryReportSha256: sha, slicerReportSha256: sha, resolvedSlicerProfileSha256: sha,
    printReady: false, physicalPrintVerified: false, exhaustive: false,
    independent: { complete: false, configuredChecksPass: false, status: 'INCOMPLETE' }, toolpath: null,
    reportFingerprints: { independent: { bytes: 40, sha256: sha } } };
}

test('optional audit transport is same-page JSON only and cannot introduce private objects or chunks', () => {
  const record = { filename: `qa-${sha}.json`, path: `assets/qa-${sha}.json`, bytes: 100, sha256: sha };
  validateAuditAsset(record);
  for (const changed of [{ ...record, path: 'https://private.example/audit.json' }, { ...record, filename: 'private-result.json' },
    { ...record, bytes: 65537 }, { ...record, parts: [] }]) assert.throws(() => validateAuditAsset(changed));
});

test('incomplete audit cannot be upgraded to success or assigned to another model', () => {
  const m = fixture(); const a = auditFixture(); validateAudit(a, m);
  a.independent.configuredChecksPass = true; assert.throws(() => validateAudit(a, m));
  a.independent.configuredChecksPass = false; a.sourceGlbSha256 = 'b'.repeat(64);
  assert.throws(() => validateAudit(a, m), /different model/u);
});

test('audit JSON hash and actual bounded bytes are checked before displaying evidence', async () => {
  const a = auditFixture(); const raw = JSON.stringify(a); const fingerprint = createHash('sha256').update(raw).digest('hex');
  const m = fixture(); m.audit = { filename: `qa-${fingerprint}.json`, path: `assets/qa-${fingerprint}.json`, bytes: Buffer.byteLength(raw), sha256: fingerprint };
  const fetched = await readAudit(m, async () => new Response(raw, { headers: { 'content-type': 'application/json' } }));
  assert.equal(fetched.value.independent.complete, false);
  await assert.rejects(readAudit(m, async () => new Response(raw.replace('INCOMPLETE', 'UNVERIFIED'), { headers: { 'content-type': 'application/json' } })), /fingerprint/u);
  await assert.rejects(readAudit(m, async () => new Response(raw + ' ', { headers: { 'content-type': 'application/json' } })), /size/u);
});

test('a claimed sampled core-fill result cannot omit its independent QA attachment', () => {
  const m = fixture(); m.cavityAssessment.status = 'PRIOR_VOID_REGIONS_FILLED_SAMPLED';
  assert.throws(() => validateModel(m), /audit file/u);
});

test('normalized GPU exports cannot acquire a manufacturing scale or conceal PBR geometry mismatch', () => {
  const m = { ...fixture(), kind: 'TEST', status: 'FAILED_GEOMETRY', model: asset('game-test.glb'),
    physicalScaleAssigned: false, dimensionsMeaning: 'NOMINAL_VIEWER_EXTENTS_ONLY', renderAppearance: 'pbr',
    renders: [{ view: 'three_quarter', asset: asset('pbr_three_quarter.png') }],
    volumeMm3: null, topology: { status: 'FAILED' }, wall: null, slicer: null, profile: null,
    downloads: {}, cavityAssessment: { ...fixture().cavityAssessment, status: 'UNASSESSED' },
    testAssessment: { reportSha256: sha, topologyMethod: 'EXACT_POSITION_WELD_ANALYSIS_ONLY',
      edgeConnectedComponents: 230, boundaryEdges: 8, nonManifoldEdges: 4418, duplicateFacesIgnoringWinding: 639,
      textureStatus: 'GEOMETRY_MISMATCH_REVIEW', matchesNeutralGeometry: false } };
  validateModel(m); m.physicalScaleAssigned = true; assert.throws(() => validateModel(m), /physical print scale/u);
  m.physicalScaleAssigned = false; m.testAssessment.matchesNeutralGeometry = true; assert.throws(() => validateModel(m));
});
