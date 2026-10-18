import { validateAsset, readVerifiedAsset, inspectEmbeddedGlb, createViewport } from './viewer-core.js';

const LABELS = { three_quarter: 'Three-quarter', front: 'Front', side: 'Side', back: 'Back' };
const BASE = new URL('./', import.meta.url);
const SHA = /^[a-f0-9]{64}$/u;
const allowed = (condition, message = 'The MAKE publication record is invalid.') => { if (!condition) throw Error(message); };
const text = (value, max = 600) => allowed(typeof value === 'string' && value.length > 0 && value.length <= max);
const number = (value, min, max) => allowed(Number.isFinite(value) && value >= min && value <= max);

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
  allowed(m.cavityAssessment && ['RESIDUAL_INTERNAL_VOIDS', 'SCREENED_NO_LARGE_INTERNAL_VOIDS', 'UNASSESSED'].includes(m.cavityAssessment.status));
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
  return m;
}

export function validateTestModel(m) {
  allowed(m?.schemaVersion === 1 && m.kind === 'TEST' && ['FAILED_GEOMETRY', 'UNSLICED'].includes(m.status));
  allowed(/^[a-z0-9][a-z0-9-]{0,79}$/u.test(m.id)); text(m.title, 100); text(m.summary);
  allowed(/^\/[a-z0-9][a-z0-9/-]*\/$/u.test(m.sourceGameUrl) && !m.sourceGameUrl.includes('//') && !m.sourceGameUrl.includes('..'));
  allowed(SHA.test(m.sourceGameSha256)); validateAsset(m.model, 'game');
  number(m.triangles, 4, 2_000_000); allowed(Number.isInteger(m.triangles));
  allowed(Array.isArray(m.dimensionsMm) && m.dimensionsMm.length === 3); m.dimensionsMm.forEach(n => number(n, .0001, 10_000));
  allowed(m.volumeMm3 === null && m.wall === null && m.slicer === null && m.profile === null
    && m.downloads && Object.keys(m.downloads).length === 0, 'Failed or unsliced tests cannot claim manufacturing files or sliced evidence.');
  allowed(m.topology?.status === (m.status === 'FAILED_GEOMETRY' ? 'FAILED' : 'UNASSESSED'));
  allowed(m.approvals && Object.keys(m.approvals).length === 4
    && ['printReady', 'physicalPrintVerified', 'visualAccepted', 'supplierAccepted'].every(k => m.approvals[k] === false));
  allowed(m.cavityAssessment?.status === 'UNASSESSED'); text(m.cavityAssessment.summary); text(m.cavityAssessment.method, 200); text(m.cavityAssessment.reviewedAt, 60);
  allowed(Array.isArray(m.renders) && m.renders.length >= 1 && m.renders.length <= 4
    && new Set(m.renders.map(r => r.view)).size === m.renders.length && m.renders.some(r => r.view === 'three_quarter'));
  for (const render of m.renders) { allowed(Object.hasOwn(LABELS, render.view)); validateAsset(render.asset, 'clay'); }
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
    if (!isMake) el('download-note').textContent = 'GLB for visual review only. No manufacturing files or sliced print profile are offered for this test.';
    el('original').href = m.sourceGameUrl; el('original').hidden = false;
    el('notice').textContent = !isMake ? 'This actual experimental export failed its geometry screen or has not been sliced. It is published for comparison, not as a print model.' : m.cavityAssessment.status === 'RESIDUAL_INTERNAL_VOIDS'
      ? 'This earlier MAKE test still contains internal voids and needs further repair. It is published for comparison; it is not an approved print model.'
      : 'This is the actual MAKE derivative. Computational assessments and their limits are shown below; no physical print is verified.';
    el('cavity-title').textContent = { RESIDUAL_INTERNAL_VOIDS: 'Internal voids remain', SCREENED_NO_LARGE_INTERNAL_VOIDS: 'Internal-void screen completed', UNASSESSED: 'Internal cavities unassessed' }[m.cavityAssessment.status];
    el('cavity').textContent = m.cavityAssessment.summary;
    facts('facts', [['Dimensions W × H × D', `${m.dimensionsMm.map(n => n.toFixed(1)).join(' × ')} mm`],
      ['Triangles', m.triangles.toLocaleString('en-US')], ['Geometry file', bytesLabel(m.model.bytes)],
      ['Mesh volume', m.volumeMm3 === null ? 'Not certified' : `${(m.volumeMm3 / 1000).toFixed(1)} cm³`]]);
    facts('checks', isMake ? [['Topology', 'Closed, consistent · 1 body'], ['Boundary edges', '0'], ['Cavity assessment', m.cavityAssessment.status === 'RESIDUAL_INTERNAL_VOIDS' ? 'Needs repair' : m.cavityAssessment.status === 'UNASSESSED' ? 'Unassessed' : 'Screened'],
      ['Smallest measured chord', m.wall.minimumSampledMm === null ? 'Unknown' : `${m.wall.minimumSampledMm.toFixed(3)} mm`],
      ['Below measured threshold', m.wall.samplesBelowThreshold.toLocaleString('en-US')], ['Missing probe hits', m.wall.missingHits.toLocaleString('en-US')],
      ['Actual slicer toolpath', `${m.slicer.layerChanges.toLocaleString('en-US')} layers`], ['Physical print', 'Not verified']]
      : [['Topology', m.topology.status === 'FAILED' ? 'Failed' : 'Unassessed'], ['Wall thickness', 'Unverified'], ['Actual slice', 'Not completed'], ['Physical print', 'Not verified']]);
    el('wall-note').textContent = isMake ? `${m.wall.samplesRequested.toLocaleString('en-US')} probes at a ${m.wall.thresholdMm} mm threshold. This is not an exhaustive minimum-wall certificate, and it does not prove a filled torso or strong joints.`
      : 'No manufacturing success is inferred from this generation or its rendered appearance.';
    el('profile-section').hidden = !isMake;
    if (isMake) {
      const p = m.profile;
      el('profile').textContent = `PLA · ${p.nozzleMm} mm nozzle · ${p.layerHeightMm} mm layers · ${p.perimeters} perimeters · ${p.infillPercent}% ${p.infillPattern} infill · ${p.supports ? 'automatic supports' : 'no supports'} · ${p.brimMm} mm brim.`;
      el('estimates').textContent = `Slicer estimates only: ${m.slicer.estimates.join(' · ')}`;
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
