import { validateAsset, readVerifiedAsset, inspectEmbeddedGlb, createViewport } from './viewer-core.js';

const LABELS = { three_quarter: 'Three-quarter', front: 'Front', side: 'Side', back: 'Back' };
const BASE = new URL('./', import.meta.url);
const SHA = /^[a-f0-9]{64}$/u;
const allowed = (condition, message = 'The MAKE publication record is invalid.') => { if (!condition) throw Error(message); };
const text = (value, max = 600) => allowed(typeof value === 'string' && value.length > 0 && value.length <= max);
const number = (value, min, max) => allowed(Number.isFinite(value) && value >= min && value <= max);

export function validateAuditAsset(asset) {
  allowed(asset && Object.keys(asset).sort().join(',') === 'bytes,filename,path,sha256');
  allowed(SHA.test(asset.sha256) && asset.filename === `qa-${asset.sha256}.json`
    && asset.path === `assets/${asset.filename}`, 'The audit is outside this model page.');
  number(asset.bytes, 1, 65536); allowed(Number.isInteger(asset.bytes));
  return asset;
}

export function validateAudit(a, model) {
  allowed(a?.schemaVersion === 1 && a.kind === 'PUBLIC_PRINT_AUDIT_SUMMARY'
    && a.sourceGlbSha256 === model.model.sha256 && a.sourceStlSha256 === model.downloads.stl.sha256,
  'The audit belongs to a different model.');
  allowed(a.printReady === false && a.physicalPrintVerified === false && a.exhaustive === false);
  for (const key of ['geometryReportSha256', 'slicerReportSha256', 'resolvedSlicerProfileSha256']) allowed(SHA.test(a[key]));
  const integer = (value, max = 6_000_000) => { number(value, 0, max); allowed(Number.isInteger(value)); };
  const flags = values => allowed(Array.isArray(values) && values.length <= 100
    && values.every(v => typeof v === 'string' && /^[A-Za-z0-9_:-]{1,160}$/u.test(v)));
  allowed(a.reportFingerprints && Object.keys(a.reportFingerprints).every(k => ['independent', 'toolpath'].includes(k)));
  for (const record of Object.values(a.reportFingerprints)) { integer(record.bytes, 1024 * 1024); allowed(record.bytes > 0 && SHA.test(record.sha256)); }
  const audit = a.independent;
  if (audit !== null) {
    allowed(audit && typeof audit.complete === 'boolean' && typeof audit.configuredChecksPass === 'boolean'
      && a.reportFingerprints.independent);
    if (!audit.complete) allowed(audit.configuredChecksPass === false && audit.status === 'INCOMPLETE');
    else {
      flags(audit.failureReasons); allowed(audit.configuredChecksPass === (audit.failureReasons.length === 0));
      allowed(Array.isArray(audit.regions) && audit.regions.length > 0 && audit.regions.length <= 64
        && new Set(audit.regions.map(r => r.id)).size === audit.regions.length);
      for (const row of audit.regions) {
        allowed(/^[a-z0-9][a-z0-9-]{0,79}$/u.test(row.id) && ['material', 'empty'].includes(row.expect)
          && ['bodyCore', 'jointCore', 'clearance'].includes(row.category));
        integer(row.samples); integer(row.matched); number(row.requiredFraction, .9, 1);
        allowed(row.samples > 0 && row.matched <= row.samples
          && row.pass === (row.matched / row.samples >= row.requiredFraction));
      }
      const wall = audit.wall;
      for (const key of ['samples', 'hits', 'missingHits', 'belowThreshold']) integer(wall[key]);
      allowed(wall.hits + wall.missingHits === wall.samples && wall.belowThreshold <= wall.hits
        && wall.exhaustive === false && wall.passed === (wall.hits > 0 && wall.belowThreshold === 0 && wall.missingHits === 0));
      number(wall.thresholdMm, .001, 50); if (wall.minimumMm !== null) number(wall.minimumMm, 0, 10_000);
      if (audit.configuredChecksPass) allowed(wall.passed && audit.regions.every(r => r.pass));
      for (const key of ['count', 'openPathSections', 'sectionsWithNestedVoidsOver1Mm2']) integer(audit.sections[key], 100_000);
      number(audit.sectionStepMaximumMm, .0001, 100);
    }
  }
  const toolpath = a.toolpath;
  if (toolpath !== null) {
    allowed(toolpath && typeof toolpath.complete === 'boolean' && typeof toolpath.passed === 'boolean'
      && a.reportFingerprints.toolpath);
    if (!toolpath.complete) allowed(toolpath.passed === false && toolpath.status === 'INCOMPLETE');
    else {
      allowed(audit?.complete === true && SHA.test(toolpath.gcodeSha256)); flags(toolpath.flags);
      allowed(toolpath.passed === (toolpath.flags.length === 0));
      for (const key of ['layerCount', 'modelLayerCount', 'supportOnlyLayerCount']) integer(toolpath[key], 100_000);
      allowed(toolpath.modelLayerCount > 0 && toolpath.modelLayerCount + toolpath.supportOnlyLayerCount <= toolpath.layerCount);
      const regions = new Map(audit.regions.map(r => [r.id, r]));
      allowed(Array.isArray(toolpath.regions) && toolpath.regions.length === regions.size
        && new Set(toolpath.regions.map(r => r.id)).size === regions.size);
      for (const row of toolpath.regions) {
        allowed(regions.get(row.id)?.expect === row.expect); flags(row.flags);
        for (const key of ['assessedModelLayers', 'layersWithLocallyUnbackedComponents', 'maximumLocallyUnbackedComponents']) integer(row[key], 100_000);
        number(row.maxNoModelSpanMm, 0, 10_000);
        for (const key of ['meanSampledModelBeadCoverage', 'meanSampledSupportBeadCoverage', 'maximumUnbackedFootprintFraction']) if (row[key] !== null) number(row[key], 0, 1);
        if (toolpath.passed) allowed(row.flags.every(flag => flag === 'SUPPORT_ONLY_ON_SOME_REGION_LAYERS'));
      }
    }
  }
  return a;
}

export async function readAudit(model, fetcher = fetch, signal) {
  const asset = validateAuditAsset(model.audit);
  const response = await fetcher(new URL(asset.path, BASE), { credentials: 'omit', redirect: 'error', cache: 'no-store', signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(30_000)]) : AbortSignal.timeout(30_000) });
  allowed(response.ok && !response.redirected && /application\/json/iu.test(response.headers.get('content-type') || ''), 'The audit file could not be read.');
  const reader = response.body.getReader(); const chunks = []; let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read(); if (done) break;
      size += value.length; allowed(size <= asset.bytes, 'The audit size differs from its record.'); chunks.push(value);
    }
  } catch (error) { await reader.cancel().catch(() => {}); throw error; }
  finally { reader.releaseLock(); }
  allowed(size === asset.bytes, 'The audit size differs from its record.');
  const bytes = new Uint8Array(size); let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length; }
  const sha = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), b => b.toString(16).padStart(2, '0')).join('');
  allowed(sha === asset.sha256, 'The audit fingerprint differs from the published record.');
  return { value: validateAudit(JSON.parse(new TextDecoder().decode(bytes)), model), bytes };
}

export function validateModel(m) {
  if (m?.kind === 'TEST') return validateTestModel(m);
  allowed(m && m.schemaVersion === 1 && m.kind === 'MAKE' && m.status === 'REVIEW_REQUIRED');
  allowed(/^[a-z0-9][a-z0-9-]{0,79}$/u.test(m.id)); text(m.title, 100); text(m.summary);
  allowed(/^\/[a-z0-9][a-z0-9/-]*\/$/u.test(m.sourceGameUrl) && !m.sourceGameUrl.includes('//') && !m.sourceGameUrl.includes('..'));
  allowed(SHA.test(m.sourceGameSha256));
  validateAsset(m.model, 'make');
  number(m.triangles, 4, 2_000_000); allowed(Number.isInteger(m.triangles));
  allowed(Array.isArray(m.dimensionsMm) && m.dimensionsMm.length === 3);
  m.dimensionsMm.forEach(n => number(n, .0001, 10_000)); number(m.volumeMm3, .0001, 1e9);
  allowed(m.topology?.watertight === true && m.topology.consistentWinding === true
    && m.topology.componentCount === 1 && m.topology.boundaryEdges === 0);
  allowed(m.approvals && Object.keys(m.approvals).length === 4
    && ['printReady', 'physicalPrintVerified', 'visualAccepted', 'supplierAccepted'].every(k => m.approvals[k] === false));
  allowed(m.cavityAssessment && ['RESIDUAL_INTERNAL_VOIDS', 'SCREENED_NO_LARGE_INTERNAL_VOIDS', 'PRIOR_VOID_REGIONS_FILLED_SAMPLED', 'UNASSESSED'].includes(m.cavityAssessment.status));
  text(m.cavityAssessment.summary); text(m.cavityAssessment.method, 200); text(m.cavityAssessment.reviewedAt, 60);
  allowed(m.wall && m.wall.exhaustive === false && ['NO_LOW_SAMPLES_NOT_CERTIFICATION', 'FAIL_SAMPLED', 'UNKNOWN'].includes(m.wall.status));
  for (const k of ['samplesRequested', 'validHits', 'missingHits', 'samplesBelowThreshold']) {
    number(m.wall[k], 0, 6_000_000); allowed(Number.isInteger(m.wall[k]));
  }
  allowed(m.wall.validHits + m.wall.missingHits === m.wall.samplesRequested);
  number(m.wall.thresholdMm, .001, 50);
  if (m.wall.minimumSampledMm !== null) number(m.wall.minimumSampledMm, .00001, 10_000);
  if (m.wall.status === 'NO_LOW_SAMPLES_NOT_CERTIFICATION') allowed(m.wall.samplesBelowThreshold === 0
    && m.wall.minimumSampledMm >= m.wall.thresholdMm);
  allowed(m.slicer?.completed === true && SHA.test(m.slicer.sourceStlSha256));
  number(m.slicer.layerChanges, 1, 100_000); number(m.slicer.extrusionMoves, 1, 100_000_000);
  allowed(Array.isArray(m.slicer.estimates) && m.slicer.estimates.length <= 12);
  m.slicer.estimates.forEach(v => text(v, 200));
  allowed(m.profile?.process === 'FDM' && m.profile.material === 'PLA'
    && m.profile.printer === 'PROVISIONAL_GENERIC_NOT_SELECTED_PRINTER');
  number(m.profile.nozzleMm, .05, 2); number(m.profile.layerHeightMm, .01, m.profile.nozzleMm);
  number(m.profile.perimeters, 1, 20); number(m.profile.infillPercent, 0, 100); number(m.profile.brimMm, 0, 100);
  text(m.profile.infillPattern, 50); allowed(typeof m.profile.supports === 'boolean');
  for (const role of ['stl', 'threeMf', 'blend']) validateAsset(m.downloads?.[role], role);
  allowed(m.slicer.sourceStlSha256 === m.downloads.stl.sha256, 'The slice belongs to a different STL.');
  allowed(Array.isArray(m.renders) && m.renders.length >= 1 && m.renders.length <= 4
    && new Set(m.renders.map(r => r.view)).size === m.renders.length && m.renders.some(r => r.view === 'three_quarter'));
  for (const render of m.renders) { allowed(Object.hasOwn(LABELS, render.view)); validateAsset(render.asset, 'clay'); }
  allowed(Array.isArray(m.notes) && m.notes.length <= 12); m.notes.forEach(v => text(v));
  if (m.audit) validateAuditAsset(m.audit);
  if (m.cavityAssessment.status === 'PRIOR_VOID_REGIONS_FILLED_SAMPLED') allowed(m.audit, 'Sampled core-fill findings need their audit file.');
  return m;
}

export function validateTestModel(m) {
  allowed(m?.schemaVersion === 1 && m.kind === 'TEST' && ['FAILED_GEOMETRY', 'UNSLICED'].includes(m.status));
  allowed(/^[a-z0-9][a-z0-9-]{0,79}$/u.test(m.id)); text(m.title, 100); text(m.summary);
  allowed(/^\/[a-z0-9][a-z0-9/-]*\/$/u.test(m.sourceGameUrl) && !m.sourceGameUrl.includes('//') && !m.sourceGameUrl.includes('..'));
  allowed(SHA.test(m.sourceGameSha256)); validateAsset(m.model, 'game');
  allowed(m.physicalScaleAssigned === false && m.dimensionsMeaning === 'NOMINAL_VIEWER_EXTENTS_ONLY'
    && ['neutral', 'pbr'].includes(m.renderAppearance), 'This test has no verified physical print scale.');
  number(m.triangles, 4, 2_000_000); allowed(Number.isInteger(m.triangles));
  allowed(Array.isArray(m.dimensionsMm) && m.dimensionsMm.length === 3); m.dimensionsMm.forEach(n => number(n, .0001, 10_000));
  allowed(m.volumeMm3 === null && m.wall === null && m.slicer === null && m.profile === null
    && m.downloads && Object.keys(m.downloads).length === 0, 'Failed or unsliced tests cannot claim manufacturing files or sliced evidence.');
  allowed(m.audit === null || m.audit === undefined, 'An unsliced test cannot publish a MAKE audit.');
  allowed(m.topology?.status === (m.status === 'FAILED_GEOMETRY' ? 'FAILED' : 'UNASSESSED'));
  allowed(m.approvals && Object.keys(m.approvals).length === 4
    && ['printReady', 'physicalPrintVerified', 'visualAccepted', 'supplierAccepted'].every(k => m.approvals[k] === false));
  allowed(m.cavityAssessment?.status === 'UNASSESSED'); text(m.cavityAssessment.summary); text(m.cavityAssessment.method, 200); text(m.cavityAssessment.reviewedAt, 60);
  allowed(Array.isArray(m.renders) && m.renders.length >= 1 && m.renders.length <= 4
    && new Set(m.renders.map(r => r.view)).size === m.renders.length && m.renders.some(r => r.view === 'three_quarter'));
  for (const render of m.renders) { allowed(Object.hasOwn(LABELS, render.view)); validateAsset(render.asset, m.renderAppearance === 'pbr' ? 'pbr' : 'clay'); }
  if (m.testAssessment) {
    const a = m.testAssessment;
    allowed(SHA.test(a.reportSha256) && a.topologyMethod === 'EXACT_POSITION_WELD_ANALYSIS_ONLY'
      && ['NOT_APPLICABLE', 'BAKED_MATCHING_GEOMETRY', 'GEOMETRY_MISMATCH_REVIEW'].includes(a.textureStatus)
      && typeof a.matchesNeutralGeometry === 'boolean');
    for (const key of ['edgeConnectedComponents', 'boundaryEdges', 'nonManifoldEdges', 'duplicateFacesIgnoringWinding']) {
      number(a[key], 0, 6_000_000); allowed(Number.isInteger(a[key]));
    }
    if (a.textureStatus === 'GEOMETRY_MISMATCH_REVIEW') allowed(a.matchesNeutralGeometry === false);
  }
  allowed(Array.isArray(m.notes) && m.notes.length <= 12); m.notes.forEach(v => text(v));
  return m;
}

export async function readManifest(fetcher = fetch) {
  const response = await fetcher(new URL('manifest.json', BASE), { credentials: 'omit', redirect: 'error', cache: 'no-store', signal: AbortSignal.timeout(30_000) });
  allowed(response.ok && /application\/json/iu.test(response.headers.get('content-type') || ''), 'The model record could not be read.');
  allowed(Number(response.headers.get('content-length') || 0) <= 65536, 'The model record is too large.');
  const reader = response.body.getReader(); const chunks = []; let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read(); if (done) break;
      size += value.length; allowed(size <= 65536, 'The model record is too large.'); chunks.push(value);
    }
  } catch (error) { await reader.cancel().catch(() => {}); throw error; }
  finally { reader.releaseLock(); }
  const bytes = new Uint8Array(size); let offset = 0;
  for (const c of chunks) { bytes.set(c, offset); offset += c.length; }
  return validateModel(JSON.parse(new TextDecoder().decode(bytes)));
}

function bytesLabel(value) { return `${(value / 1048576).toFixed(1)} MiB`; }

async function start() {
  const el = id => document.getElementById(id);
  const life = new AbortController(); const urls = new Set(); const imageCache = new Map();
  let m; let viewport; let pending; let request; let generation = 0; let dead = false; let downloading = false;
  const kind = () => m?.kind === 'MAKE' ? 'MAKE' : 'TEST';
  const status = text => { el('status').textContent = text; };
  const controls = active => document.querySelectorAll('[data-action],[data-view]').forEach(b => { b.disabled = !active; });
  const clear = () => {
    generation++; request?.abort(); pending?.dispose(); pending = null; viewport?.dispose(); viewport = null;
    controls(false); el('canvas-host').hidden = true; el('loading').hidden = true;
    el('load-panel').hidden = !m; el('poster').hidden = !el('poster').src;
  };
  const image = async asset => {
    if (imageCache.has(asset.sha256)) return imageCache.get(asset.sha256);
    const promise = (async () => {
      const bytes = await readVerifiedAsset(asset, { signal: life.signal });
      const url = URL.createObjectURL(new Blob([bytes], { type: 'image/png' })); urls.add(url);
      const probe = new Image(); probe.src = url;
      try { await probe.decode(); allowed(probe.naturalWidth * probe.naturalHeight <= 16_777_216, 'Image dimensions exceed preview limits.'); }
      catch (e) { URL.revokeObjectURL(url); urls.delete(url); throw e; }
      finally { probe.src = ''; }
      if (dead) { URL.revokeObjectURL(url); urls.delete(url); throw new DOMException('Canceled', 'AbortError'); }
      return url;
    })();
    imageCache.set(asset.sha256, promise); return promise;
  };
  const showPoster = async render => {
    const token = generation;
    try {
      const url = await image(render.asset); if (dead || token !== generation || viewport || pending) return;
      el('poster').src = url; el('poster').hidden = false;
      el('view-label').textContent = LABELS[render.view]; el('stage-label').textContent = `${kind()} / saved render`;
    } catch (e) { if (!dead && token === generation) status(`Saved render unavailable: ${e.message}`); }
  };
  const facts = (id, rows) => {
    const list = el(id); list.replaceChildren();
    for (const [label, value] of rows) { const row = document.createElement('div');
      const dt = document.createElement('dt'); dt.textContent = label;
      const dd = document.createElement('dd'); dd.textContent = value; row.append(dt, dd); list.append(row); }
  };
  const open = async () => {
    if (!m) return; clear(); const token = generation; request = new AbortController(); const signal = request.signal;
    el('load-panel').hidden = true; el('loading').hidden = false; el('progress').value = 0;
    el('phase').textContent = `Preparing interactive ${kind()} viewer…`; let created;
    try {
      created = await createViewport(el('canvas-host'), { rotation() {}, lost() {
        if (token !== generation) return; clear(); status('The device released its 3D context. Saved views and downloads remain available.');
      } }, () => !dead && token === generation && !signal.aborted);
      if (dead || token !== generation) { created.dispose(); return; } pending = created;
      const bytes = await readVerifiedAsset(m.model, { signal, onProgress: ratio => {
        if (token !== generation) return; const percent = Math.floor(ratio * 100); el('progress').value = percent;
        el('phase').textContent = `Downloading and verifying ${kind()} · ${percent}%`;
      } });
      const actual = inspectEmbeddedGlb(bytes);
      allowed(actual.triangles === m.triangles, 'The actual triangle count differs from its publication record.');
      if (dead || token !== generation) { created.dispose(); return; }
      el('phase').textContent = 'Preparing actual geometry…'; el('canvas-host').hidden = false;
      const ready = await created.load(bytes, m, `${m.title} — actual ${kind()} geometry`);
      if (dead || token !== generation || !ready) { created.dispose(); return; }
      viewport = created; pending = null; el('poster').hidden = true; el('loading').hidden = true;
      el('stage-label').textContent = `${kind()} / interactive 3D`; el('view-label').textContent = 'Drag to explore'; controls(true);
      status(`Actual ${kind()} loaded. File hash, size, triangle count and dimensions verified. Read the cavity and print assessments.`);
    } catch (e) {
      created?.dispose(); if (pending === created) pending = null;
      if (dead || token !== generation) return;
      clear(); status(signal.aborted ? 'Loading canceled.' : `${e.message} Saved renders and downloads remain available.`);
    }
  };
  const download = async asset => {
    if (downloading) return; downloading = true;
    const buttons = [...document.querySelectorAll('.download')]; buttons.forEach(b => { b.disabled = true; });
    try {
      el('download-status').textContent = `Downloading and verifying ${bytesLabel(asset.bytes)}…`;
      const data = await readVerifiedAsset(asset, { signal: life.signal }); if (dead) return;
      const url = URL.createObjectURL(new Blob([data], { type: 'application/octet-stream' })); urls.add(url);
      const a = document.createElement('a'); a.href = url; a.download = asset.filename; document.body.append(a); a.click(); a.remove();
      setTimeout(() => { URL.revokeObjectURL(url); urls.delete(url); }, 60_000);
      el('download-status').textContent = 'SHA-256 and file size match the published model record.';
    } catch (e) { if (!dead) el('download-status').textContent = e.message; }
    finally { downloading = false; buttons.forEach(b => { b.disabled = false; }); }
  };
  el('load').addEventListener('click', () => void open());
  el('cancel').addEventListener('click', () => { clear(); status('Loading canceled.'); });
  document.querySelectorAll('[data-action]').forEach(b => b.addEventListener('click', () => viewport?.action(b.dataset.action)));
  document.querySelectorAll('[data-view]').forEach(b => b.addEventListener('click', () => { viewport?.view(b.dataset.view); el('view-label').textContent = LABELS[b.dataset.view]; }));
  window.addEventListener('pagehide', () => { dead = true; life.abort(); clear(); urls.forEach(u => URL.revokeObjectURL(u)); urls.clear(); }, { once: true });
  try {
    m = await readManifest(); if (dead) return;
    const isMake = m.kind === 'MAKE';
    document.title = `${m.title} — ${kind()} — WORLDIFACT`; el('title').textContent = m.title; el('summary').textContent = m.summary;
    el('kind-label').textContent = isMake ? 'MAKE / ACTUAL FDM GEOMETRY' : 'TEST / ACTUAL EXPERIMENTAL EXPORT';
    el('selected-kind').textContent = isMake ? 'MAKE · this manufacturing derivative' : 'TEST · failed or unsliced export';
    el('model-heading').textContent = `${kind()} / geometry for review`; el('render-title').textContent = `Rendered from this ${kind()} geometry`;
    el('load').textContent = `Open ${kind()} in interactive 3D`; el('poster').alt = `Actual neutral render of this ${kind()} geometry`;
    el('download-title').textContent = `Download this ${kind()}`;
    if (!isMake) {
      el('download-note').textContent = 'GLB for visual review only. Its normalized viewer coordinates have no assigned physical print scale. No manufacturing files or sliced print profile are offered.';
      el('poster').alt = `Actual ${m.renderAppearance} render of this TEST export`;
      el('appearance-note').textContent = m.renderAppearance === 'pbr'
        ? 'Actual PBR export with its embedded textures. Its geometry is assessed separately from the neutral export.'
        : 'Actual neutral export. This view contains no color-texture or physical-print approval.';
    }
    el('original').href = m.sourceGameUrl; el('original').hidden = false;
    el('notice').textContent = !isMake ? 'This actual experimental export failed its geometry screen or has not been sliced. It is published for comparison, not as a print model.' : m.cavityAssessment.status === 'RESIDUAL_INTERNAL_VOIDS'
      ? 'This earlier MAKE test still contains internal voids and needs further repair. It is published for comparison; it is not an approved print model.'
      : 'This is the actual MAKE derivative. Computational assessments and their limits are shown below; no physical print is verified.';
    if (!isMake && m.testAssessment?.textureStatus === 'GEOMETRY_MISMATCH_REVIEW') el('notice').textContent += ' The PBR bake changed geometry relative to the neutral export; that mismatch remains unresolved.';
    el('cavity-title').textContent = { RESIDUAL_INTERNAL_VOIDS: 'Internal voids remain', SCREENED_NO_LARGE_INTERNAL_VOIDS: 'Internal-void screen completed', PRIOR_VOID_REGIONS_FILLED_SAMPLED: 'Previously hollow core regions sampled', UNASSESSED: 'Internal cavities unassessed' }[m.cavityAssessment.status];
    el('cavity').textContent = m.cavityAssessment.summary;
    facts('facts', [isMake ? ['Dimensions W × H × D', `${m.dimensionsMm.map(n => n.toFixed(1)).join(' × ')} mm`] : ['Physical print scale', 'Unassigned · normalized export'],
      ['Triangles', m.triangles.toLocaleString('en-US')], ['Geometry file', bytesLabel(m.model.bytes)],
      ['Mesh volume', m.volumeMm3 === null ? 'Not certified' : `${(m.volumeMm3 / 1000).toFixed(1)} cm³`]]);
    facts('checks', isMake ? [['Topology', 'Closed, consistent · 1 body'], ['Boundary edges', '0'], ['Cavity assessment', m.cavityAssessment.status === 'RESIDUAL_INTERNAL_VOIDS' ? 'Needs repair' : m.cavityAssessment.status === 'UNASSESSED' ? 'Unassessed' : m.cavityAssessment.status === 'PRIOR_VOID_REGIONS_FILLED_SAMPLED' ? 'Selected core regions sampled' : 'Screened'],
      ['Smallest measured chord', m.wall.minimumSampledMm === null ? 'Unknown' : `${m.wall.minimumSampledMm.toFixed(3)} mm`],
      ['Below measured threshold', m.wall.samplesBelowThreshold.toLocaleString('en-US')], ['Missing probe hits', m.wall.missingHits.toLocaleString('en-US')],
      ['Actual slicer toolpath', `${m.slicer.layerChanges.toLocaleString('en-US')} layers`], ['Physical print', 'Not verified']]
      : [['Topology', m.topology.status === 'FAILED' ? 'Failed' : 'Unassessed'], ['Wall thickness', 'Unverified'], ['Actual slice', 'Not completed'], ['Physical print', 'Not verified']]);
    if (!isMake && m.testAssessment) {
      const a = m.testAssessment;
      facts('checks', [['Geometry screen', m.topology.status === 'FAILED' ? 'Failed' : 'Unassessed'],
        ['Edge-connected bodies', a.edgeConnectedComponents.toLocaleString('en-US')],
        ['Boundary / nonmanifold edges', `${a.boundaryEdges.toLocaleString('en-US')} / ${a.nonManifoldEdges.toLocaleString('en-US')}`],
        ['Duplicate triangles', a.duplicateFacesIgnoringWinding.toLocaleString('en-US')],
        ['PBR vs neutral geometry', a.textureStatus === 'NOT_APPLICABLE' ? 'Neutral export' : a.matchesNeutralGeometry ? 'Matched' : 'Mismatch · unresolved'],
        ['Wall thickness / slicing', 'Unverified / not completed'], ['Physical print', 'Not verified']]);
    }
    el('wall-note').textContent = isMake ? `${m.wall.samplesRequested.toLocaleString('en-US')} probes at a ${m.wall.thresholdMm} mm threshold. This is not an exhaustive minimum-wall certificate, and it does not prove a filled torso or strong joints.`
      : 'Topology counts use exact-position welding for analysis only, so UV seams are not counted as separate bodies. The published source bytes are unchanged. No manufacturing success is inferred.';
    el('profile-section').hidden = !isMake;
    if (isMake) {
      const p = m.profile;
      el('profile').textContent = `PLA · ${p.nozzleMm} mm nozzle · ${p.layerHeightMm} mm layers · ${p.perimeters} perimeters · ${p.infillPercent}% ${p.infillPattern} infill · ${p.supports ? 'automatic supports' : 'no supports'} · ${p.brimMm} mm brim.`;
      el('estimates').textContent = `Slicer estimates only: ${m.slicer.estimates.join(' · ')}`;
    }
    el('audit-section').hidden = !isMake;
    if (isMake && m.audit) {
      el('audit-status').textContent = 'Verifying the exact model-bound QA measurements…';
      readAudit(m, fetch, life.signal).then(({ value: qa, bytes }) => {
        if (dead) return;
        el('audit-details').hidden = false;
        const independent = qa.independent; const toolpath = qa.toolpath;
        el('audit-status').textContent = independent?.complete
          ? independent.configuredChecksPass ? 'Configured independent checks completed. Physical printing remains unverified.'
            : 'Independent checks completed with remaining failures. Read the measurements below.'
          : 'Independent checks are incomplete or unavailable. No passed geometry assessment is inferred.';
        const count = n => n.toLocaleString('en-US');
        const summary = category => {
          const rows = independent.regions.filter(r => r.category === category);
          return rows.length ? `${rows.filter(r => r.pass).length} / ${rows.length} regions · ${count(rows.reduce((n, r) => n + r.matched, 0))} / ${count(rows.reduce((n, r) => n + r.samples, 0))} samples matched` : 'Unassessed';
        };
        facts('audit-core', independent?.complete ? [
          ['Body-core material probes', summary('bodyCore')], ['Joint-core material probes', summary('jointCore')],
          ['Required clearances', summary('clearance')], ['Independent wall screen', independent.wall.passed ? 'No low or missing samples · not certification' : 'Failed or incomplete'],
          ['Thin / missing probes', `${count(independent.wall.belowThreshold)} / ${count(independent.wall.missingHits)} of ${count(independent.wall.samples)}`],
          ['Minimum measured chord', independent.wall.minimumMm === null ? 'Unknown' : `${independent.wall.minimumMm.toFixed(3)} mm · target ${independent.wall.thresholdMm} mm`],
          ['Sections with nested voids > 1 mm²', `${independent.sections.sectionsWithNestedVoidsOver1Mm2} / ${independent.sections.count} · inspect region results`]]
          : [['Independent core / wall audit', 'Incomplete or unavailable']]);
        facts('audit-toolpath', toolpath?.complete ? [
          ['Configured region checks', toolpath.passed ? 'Passed · computational only' : 'Further review required'],
          ['Layers with model extrusion', count(toolpath.modelLayerCount)], ['Support-only layers', count(toolpath.supportOnlyLayerCount)],
          ['Largest no-model span in material probes', `${Math.max(0, ...toolpath.regions.filter(r => r.expect === 'material').map(r => r.maxNoModelSpanMm)).toFixed(2)} mm`],
          ['Support footprint in material probes', `${(Math.max(0, ...toolpath.regions.filter(r => r.expect === 'material').map(r => r.meanSampledSupportBeadCoverage || 0)) * 100).toFixed(1)}% maximum mean coverage`],
          ['Regions with locally unbacked segments', `${toolpath.regions.filter(r => r.layersWithLocallyUnbackedComponents > 0).length} / ${toolpath.regions.length} · review joints and supports`],
          ['Largest locally unbacked footprint', `${(Math.max(0, ...toolpath.regions.map(r => r.maximumUnbackedFootprintFraction || 0)) * 100).toFixed(1)}% · local diagnostic, not a strength test`],
          ['Physical strength / appearance', 'Unverified']]
          : [['Model-versus-support toolpath audit', 'Incomplete or unavailable']]);
        const b = document.createElement('button'); b.type = 'button'; b.className = 'download'; b.textContent = 'Download measured QA summary · JSON';
        b.addEventListener('click', () => {
          const url = URL.createObjectURL(new Blob([bytes], { type: 'application/json' })); urls.add(url);
          const a = document.createElement('a'); a.href = url; a.download = m.audit.filename; document.body.append(a); a.click(); a.remove();
          setTimeout(() => { URL.revokeObjectURL(url); urls.delete(url); }, 60_000);
        });
        el('qa-downloads').append(b);
      }).catch(() => { if (!dead) el('audit-status').textContent = 'The attached QA file could not be verified. Its check results are not displayed.'; });
    }
    el('size').textContent = `${bytesLabel(m.model.bytes)} · SHA-256 verified`; el('load').disabled = false;
    const downloadable = isMake ? [['MAKE · 3MF', m.downloads.threeMf], ['MAKE · STL', m.downloads.stl], ['MAKE · GLB', m.model], ['MAKE · Blender', m.downloads.blend]] : [['TEST · GLB', m.model]];
    for (const [label, asset] of downloadable) {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'download';
      const name = document.createElement('span'); name.textContent = label; const size = document.createElement('small'); size.textContent = bytesLabel(asset.bytes);
      b.append(name, size); b.addEventListener('click', () => void download(asset)); el('downloads').append(b);
    }
    for (const note of m.notes) { const li = document.createElement('li'); li.textContent = note; el('notes').append(li); }
    for (const render of m.renders) {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'render'; b.setAttribute('aria-label', `Show actual ${kind()} ${LABELS[render.view]} render`);
      const img = document.createElement('img'); img.alt = ''; const label = document.createElement('span'); label.textContent = `${LABELS[render.view]} · ${kind()}`; b.append(img, label); el('renders').append(b);
      image(render.asset).then(url => { if (!dead) img.src = url; }).catch(() => { label.textContent = 'Saved render unavailable'; });
      b.addEventListener('click', () => { clear(); void showPoster(render); status(`Saved render of this ${kind()} geometry. Open interactive 3D to rotate the actual file.`); });
    }
    void showPoster(m.renders.find(r => r.view === 'three_quarter'));
  } catch (e) { el('notice').textContent = e.message; status('No fallback or substitute model is displayed.'); }
}

if (typeof document !== 'undefined' && document.getElementById('stage-content')) void start();
