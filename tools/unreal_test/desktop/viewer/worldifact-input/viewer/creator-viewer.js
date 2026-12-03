/**
 * WORLDIFACT Creator Mouse — original Sebastian / Planet concept.
 * Optional, local-only semantic controls over the unmodified original GLB.
 * Renderer: Three.js r186 (MIT), bundled relative ES modules.
 * This viewer emits local control events. The private noVNC adapter maps them to remote desktop input.
 */
export const CREATOR_MODEL = Object.freeze({
  bytes: 26305264,
  sha256: 'ae5548b2fa84bf3ebc08519d34ea06e4d274d6640fb3491f88b9e39902414cee',
  triangles: 323626,
  texturePixels: 8192,
  url: 'https://worldifact.com/library/public-file/studio-codex-detail-8K.glb',
  showcase: 'https://worldifact.com/atelier/creator-mouse.html',
});

export function controlForNodeName(name) {
  if (name === 'Left click') return 'primary-click';
  if (name === 'Right click') return 'secondary-click';
  const numbered = /^(?:Thumb switch|Thumb legend) ([1-6])$/.exec(name);
  if (numbered) return `button-${numbered[1]}`;
  if (/^(?:Thumb dial(?: bezel)?|Dial chamfer|Knurl(?:\.\d+)?)$/.test(name)) return 'encoder';
  if (/^(?:Low joystick(?: bezel)?|Joystick notch(?:\.\d+)?)$/.test(name)) return 'joystick';
  if (/^(?:Scroll wheel|Wheel tread)(?:\.\d+)?$/.test(name)) return 'scroll-wheel';
  if (/^(?:Canopy \||Key window |Physical RGB key |Command key |Etched icon )/.test(name)) return 'toggle-keyboard';
  return null;
}

export function normalizedJoystick(x, y) {
  if (!Number.isFinite(x) || !Number.isFinite(y)) return {x: 0, y: 0};
  const length = Math.hypot(x, y);
  return length > 1 ? {x: x / length, y: y / length} : {x, y};
}

/** Fail closed before GLTFLoader can request any resource from the document. */
export function inspectCreatorGLB(buffer) {
  if (!(buffer instanceof ArrayBuffer) || buffer.byteLength !== CREATOR_MODEL.bytes) throw new Error('Original model byte length mismatch.');
  const view = new DataView(buffer);
  if (view.getUint32(0, true) !== 0x46546c67 || view.getUint32(4, true) !== 2 || view.getUint32(8, true) !== buffer.byteLength) throw new Error('Invalid GLB header.');
  const length = view.getUint32(12, true);
  if (view.getUint32(16, true) !== 0x4e4f534a || length > buffer.byteLength - 20) throw new Error('Invalid GLB JSON chunk.');
  const doc = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 20, length)));
  if (doc.asset?.version !== '2.0') throw new Error('Unsupported glTF version.');
  if ([...(doc.buffers || []), ...(doc.images || [])].some(item => 'uri' in item)) throw new Error('External or data resource URI is not allowed.');
  if ((doc.extensionsRequired || []).length) throw new Error('Unexpected required extension.');
  return doc;
}

/** Bound the network body before allocation can grow beyond the pinned asset. */
export async function readOriginalModelResponse(response) {
  async function rejectResponse(message) {
    try {await response.body?.cancel();} catch (_) { /* Already closed or locked. */ }
    throw new Error(message);
  }
  const declared = response.headers?.get('content-length');
  if (declared !== null && declared !== undefined && (!/^\d+$/.test(declared) || Number(declared) > CREATOR_MODEL.bytes)) return rejectResponse('Model response exceeds the pinned byte limit.');
  const mime = response.headers?.get('content-type')?.split(';')[0].trim().toLowerCase();
  if (mime && !['model/gltf-binary', 'application/octet-stream'].includes(mime)) return rejectResponse('Model response has an unexpected content type.');
  const reader = response.body?.getReader();
  if (!reader) throw new Error('Bounded model response streaming is unavailable.');
  const bytes = new Uint8Array(CREATOR_MODEL.bytes);
  let offset = 0;
  try {
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      if (value.byteLength > bytes.byteLength - offset) throw new Error('Model response exceeds the pinned byte limit.');
      bytes.set(value, offset); offset += value.byteLength;
    }
    if (offset !== bytes.byteLength) throw new Error('Original model byte length mismatch.');
    return bytes.buffer;
  } catch (error) {await reader.cancel().catch(() => {}); throw error;}
  finally {reader.releaseLock();}
}

const CONTROL_LABELS = Object.freeze({
  'button-1': 'F1 · button 1', 'button-2': 'F2 · button 2', 'button-3': 'F3 · button 3',
  'button-4': 'F4 · button 4', 'button-5': 'F5 · button 5', 'button-6': 'F6 · button 6',
  encoder: 'Thumb dial', joystick: 'Thumb joystick', 'scroll-wheel': 'Top scroll wheel',
  'toggle-keyboard': 'Show or hide Codex keyboard',
  'primary-click': 'Klik zdalnego pulpitu', 'secondary-click': 'Prawy klik zdalnego pulpitu',
});
const MODULE_ROOT = new URL('.', import.meta.url);

function safeLocalURL(value, defaultRelative) {
  const url = new URL(value || defaultRelative, MODULE_ROOT);
  // The public demo is same-origin; extension assets are in this same extension.
  // Never send page data or fall back to another origin when a resource fails.
  if (url.protocol !== MODULE_ROOT.protocol || url.host !== MODULE_ROOT.host || url.username || url.password) throw new Error('Viewer assets must be bundled or same-origin.');
  if (!['https:', 'http:', 'chrome-extension:', 'moz-extension:'].includes(url.protocol)) throw new Error('Serve this viewer over HTTP(S) or as a bundled extension.');
  return url.href;
}

function element(document, tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/**
 * Call only after explicit user activation, never at page startup.
 * The handle is returned promptly; .ready settles after the optional model load.
 * onControl receives the original trusted event, never a synthetic replacement.
 * onStatus receives {mode:'2d'|'3d',phase,message}. No network except the passed
 * same-origin model and bundled resources; no model fetch if WebGL2 is absent.
 */
export async function mountCreatorViewer({container, modelUrl, posterUrl, onControl = () => {}, onStatus = () => {}, onCancel = () => {}} = {}) {
  if (!container?.ownerDocument || typeof onControl !== 'function' || typeof onStatus !== 'function' || typeof onCancel !== 'function') throw new TypeError('A DOM container and callbacks are required.');
  const document = container.ownerDocument;
  const window = document.defaultView;
  const modelHref = safeLocalURL(modelUrl, './assets/creator-mouse-original-8K.glb');
  const posterHref = safeLocalURL(posterUrl, './creator-mouse.jpg');
  const controller = new AbortController();
  const listeners = [];
  const root = element(document, 'section', 'cw-viewer');
  root.setAttribute('aria-label', 'WORLDIFACT Creator Mouse controls');
  const stylesheet = element(document, 'link');
  stylesheet.rel = 'stylesheet';
  stylesheet.href = new URL('creator-viewer.css', MODULE_ROOT).href;
  root.append(stylesheet);
  const status = element(document, 'p', 'cw-status', '2D controls · checking optional WebGL2…');
  status.setAttribute('role', 'status');
  status.setAttribute('aria-live', 'polite');
  const stage = element(document, 'div', 'cw-stage');
  const poster = element(document, 'img', 'cw-poster');
  poster.src = posterHref;
  poster.alt = 'Original WORLDIFACT Creator Mouse — six numbered side buttons, dial, joystick and top keys.';
  poster.width = 840; poster.height = 560; poster.draggable = false;
  const hotspots = element(document, 'div', 'cw-hotspots');
  const canvas = element(document, 'canvas', 'cw-canvas');
  canvas.hidden = true;
  canvas.tabIndex = 0;
  canvas.setAttribute('aria-label', 'Real Creator Mouse 3D model. Drag background to orbit. Use accessible controls below.');
  stage.append(poster, hotspots, canvas);
  const feedback = element(document, 'output', 'cw-feedback', 'Ready · no command active');
  feedback.setAttribute('aria-live', 'polite');
  const controls = element(document, 'div', 'cw-controls');
  controls.setAttribute('aria-label', 'Accessible Creator Mouse controls');
  const caption = element(document, 'p', 'cw-caption');
  caption.append(document.createTextNode('Original Creator Mouse / Edition Codex Micro · Sebastian / Planet. Existing WORLDIFACT library asset; 1K / 4K / 8K are library quality labels, not CAD accuracy or product certification. '));
  const source = element(document, 'a', '', 'Original showcase');
  source.href = CREATOR_MODEL.showcase; source.target = '_blank'; source.rel = 'noopener noreferrer';
  caption.append(source);
  const help = element(document, 'p', 'cw-help', 'The top canopy, icons and four modeled top keys form one software keyboard toggle area, not individually programmed hardware keys. Primary and secondary buttons operate the pointer on the connected noVNC desktop. Decorative LEDs, USB socket, underside power switch and shell are not independently interactive.');
  root.append(status, stage, feedback, controls, help, caption);
  container.append(root);

  let destroyed = false, mode = '2d', renderer = null, scene = null, orbit = null, frame = 0, resizeObserver = null;
  let model = null, THREE = null, raycaster = null, camera = null, drag = null, glContext = null, suppressContextLoss = false;
  const lightsByControl = new Map(), uiByControl = new Map(), activeInputs = new Map();
  const keyboardHolds = new Map();
  const disposeMaterials = new Set(), disposeTextures = new Set();
  const timers = new Map();
  const state = new Map();

  function listen(target, name, fn, options) {
    target.addEventListener(name, fn, options);
    listeners.push(() => target.removeEventListener(name, fn, options));
  }
  function report(phase, message) {
    if (destroyed) return;
    status.textContent = message;
    onStatus({mode, phase, message});
  }
  function registerUI(id, node) {
    node.dataset.controlId = id;
    if (!uiByControl.has(id)) uiByControl.set(id, []);
    uiByControl.get(id).push(node);
  }
  function requestRender() {
    if (destroyed || !renderer || !scene || !camera || frame) return;
    frame = window.requestAnimationFrame(() => {
      frame = 0;
      if (!destroyed && renderer) try {renderer.render(scene, camera);} catch (_) {
        controller.abort(); fallback('The renderer failed. The original poster and local controls remain available.');
      }
    });
  }
  function setControlState({controlId, active = false, mode: controlMode = ''} = {}) {
    if (destroyed || !Object.hasOwn(CONTROL_LABELS, controlId)) return;
    state.set(controlId, Boolean(active));
    for (const node of uiByControl.get(controlId) || []) {
      node.dataset.active = String(Boolean(active));
      if (node.tagName === 'BUTTON') node.setAttribute('aria-pressed', String(Boolean(active)));
    }
    for (const item of lightsByControl.get(controlId) || []) {
      if (active) {item.material.emissive.setHex(0x54fbd2); item.material.emissiveIntensity = 1.15;}
      else {item.material.emissive.copy(item.color); item.material.emissiveIntensity = item.intensity;}
    }
    if (controlMode) feedback.textContent = `${CONTROL_LABELS[controlId]} · ${String(controlMode).slice(0, 100)}`;
    requestRender();
  }
  function emit(id, kind, phase, value, event, sourceMode = mode === '3d' ? 'creator-3d' : 'creator-2d-fallback') {
    if (destroyed || !event?.isTrusted) return;
    const active = !['release', 'end', 'cancel'].includes(phase);
    setControlState({controlId: id, active});
    const description = typeof value === 'object' ? `x ${value.x.toFixed(2)}, y ${value.y.toFixed(2)}` : String(value);
    feedback.textContent = `${CONTROL_LABELS[id]} · ${phase} · ${description}`;
    if (id === 'joystick') for (const node of uiByControl.get(id) || []) {
      node.style.setProperty('--cw-x', `${(value?.x || 0) * 22}px`);
      node.style.setProperty('--cw-y', `${(value?.y || 0) * -22}px`);
    }
    if (kind === 'encoder') {
      const previous = timers.get(id); if (previous) window.clearTimeout(previous);
      timers.set(id, window.setTimeout(() => {timers.delete(id); setControlState({controlId: id, active: false});}, 180));
    }
    onControl({controlId: id, kind, phase, value, event, source: sourceMode});
  }
  function releaseInput(key, event, cancelled = false) {
    const input = activeInputs.get(key); if (!input) return;
    activeInputs.delete(key);
    if (input.kind === 'button') emit(input.id, 'button', 'release', 0, event, input.source);
    else if (input.kind === 'joystick') emit(input.id, 'joystick', cancelled ? 'cancel' : 'end', {x: 0, y: 0}, event, input.source);
    else setControlState({controlId: input.id, active: false});
    if (input.target?.hasPointerCapture?.(input.pointerId)) input.target.releasePointerCapture(input.pointerId);
  }
  function busy(id) {return [...activeInputs.values()].some(input => input.id === id);}
  function bindButton(node, id) {
    registerUI(id, node); node.type = 'button'; node.setAttribute('aria-pressed', 'false');
    listen(node, 'pointerdown', event => {
      if (!event.isTrusted || event.button !== 0) return;
      event.preventDefault();
      if (activeInputs.has(`p${event.pointerId}`) || busy(id)) return;
      node.setPointerCapture(event.pointerId);
      activeInputs.set(`p${event.pointerId}`, {id, kind: 'button', target: node, pointerId: event.pointerId, source: 'creator-2d-fallback'});
      emit(id, 'button', 'press', 1, event, 'creator-2d-fallback');
    });
    for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) listen(node, name, event => releaseInput(`p${event.pointerId}`, event, name !== 'pointerup'));
    listen(node, 'keydown', event => {
      if (!event.isTrusted || ![' ', 'Enter'].includes(event.key)) return;
      event.preventDefault(); if (event.repeat || activeInputs.has(node) || busy(id)) return;
      activeInputs.set(node, {id, kind: 'button', source: 'creator-2d-fallback'});
      emit(id, 'button', 'press', 1, event, 'creator-2d-fallback');
    });
    listen(node, 'keyup', event => {if ([' ', 'Enter'].includes(event.key)) {event.preventDefault(); releaseInput(node, event);}});
    listen(node, 'blur', event => releaseInput(node, event, true));
    // Assistive activation produces a trusted click without a preceding pointer.
    listen(node, 'click', event => {if (event.isTrusted && event.detail === 0) {emit(id, 'button', 'press', 1, event, 'creator-2d-fallback'); emit(id, 'button', 'release', 0, event, 'creator-2d-fallback');}});
  }
  function bindAnalog(node, id, kind) {
    registerUI(id, node); node.tabIndex = 0; node.setAttribute('role', 'group');
    node.setAttribute('aria-label', `${CONTROL_LABELS[id]}. Drag, or use arrow keys.`);
    listen(node, 'pointerdown', event => {
      if (!event.isTrusted || event.button !== 0 || busy(id)) return;
      event.preventDefault(); node.focus({preventScroll: true}); node.setPointerCapture(event.pointerId);
      const key = `p${event.pointerId}`;
      activeInputs.set(key, {id, kind, target: node, pointerId: event.pointerId, x: event.clientX, y: event.clientY, last: 0, source: 'creator-2d-fallback'});
      if (kind === 'joystick') emit(id, kind, 'start', {x: 0, y: 0}, event, 'creator-2d-fallback');
      else setControlState({controlId: id, active: true});
    });
    listen(node, 'pointermove', event => {
      const input = activeInputs.get(`p${event.pointerId}`); if (!input || input.target !== node || !event.isTrusted) return;
      event.preventDefault();
      if (kind === 'joystick') emit(id, kind, 'move', normalizedJoystick((event.clientX - input.x) / 35, (input.y - event.clientY) / 35), event, input.source);
      else {
        const tick = Math.trunc((event.clientX - input.x + input.y - event.clientY) / 12);
        if (tick !== input.last) {emit(id, kind, 'change', tick - input.last, event, input.source); input.last = tick;}
      }
    });
    for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) listen(node, name, event => releaseInput(`p${event.pointerId}`, event, name !== 'pointerup'));
    listen(node, 'wheel', event => {
      if (kind !== 'encoder' || !event.isTrusted || !event.deltaY) return;
      event.preventDefault(); emit(id, kind, 'change', Math.sign(event.deltaY), event, 'creator-2d-fallback');
    }, {passive: false});
    const held = new Set();
    if (kind === 'joystick') keyboardHolds.set(node, {held, id});
    function arrowValue() {return normalizedJoystick(Number(held.has('ArrowRight')) - Number(held.has('ArrowLeft')), Number(held.has('ArrowUp')) - Number(held.has('ArrowDown')));}
    listen(node, 'keydown', event => {
      if (!event.isTrusted || !event.key.startsWith('Arrow')) return;
      event.preventDefault();
      if (kind === 'encoder') emit(id, kind, 'change', ['ArrowRight', 'ArrowUp'].includes(event.key) ? 1 : -1, event, 'creator-2d-fallback');
      else {const first = !held.size; held.add(event.key); emit(id, kind, first ? 'start' : 'move', arrowValue(), event, 'creator-2d-fallback');}
    });
    listen(node, 'keyup', event => {
      if (kind !== 'joystick' || !held.delete(event.key)) return;
      event.preventDefault(); emit(id, kind, held.size ? 'move' : 'end', arrowValue(), event, 'creator-2d-fallback');
    });
    listen(node, 'blur', event => {if (held.size) {held.clear(); emit(id, kind, 'cancel', {x: 0, y: 0}, event, 'creator-2d-fallback');}});
  }

  const positions = [[70.8, 57.4], [73.5, 59], [73.8, 64.1], [71.4, 68.3], [68.8, 66.9], [68.3, 61.6]];
  for (let i = 1; i <= 6; i++) {
    const id = `button-${i}`;
    const hot = element(document, 'button', 'cw-hotspot cw-petal', String(i));
    hot.style.left = `${positions[i - 1][0]}%`; hot.style.top = `${positions[i - 1][1]}%`;
    hot.setAttribute('aria-label', `${CONTROL_LABELS[id]} · 2D reference hotspot`);
    bindButton(hot, id); hotspots.append(hot);
    const button = element(document, 'button', 'cw-key', CONTROL_LABELS[id]);
    bindButton(button, id); controls.append(button);
  }
  const top = element(document, 'button', 'cw-hotspot cw-top', 'Keyboard');
  bindButton(top, 'toggle-keyboard'); hotspots.append(top);
  const keyboard = element(document, 'button', 'cw-key cw-keyboard', 'Codex keyboard');
  bindButton(keyboard, 'toggle-keyboard'); controls.append(keyboard);
  for (const [id, label] of [['primary-click', 'Primary click'], ['secondary-click', 'Secondary action']]) {
    const button = element(document, 'button', 'cw-key cw-main-button', label);
    bindButton(button, id); controls.append(button);
    const hot = element(document, 'button', `cw-hotspot cw-${id}-hotspot`, label);
    bindButton(hot, id); hotspots.append(hot);
  }
  for (const [id, kind, label] of [['encoder', 'encoder', 'Dial ↔'], ['joystick', 'joystick', 'Joystick'], ['scroll-wheel', 'encoder', 'Wheel ↕']]) {
    const analog = element(document, 'div', `cw-analog cw-${id}`);
    analog.append(element(document, 'span', 'cw-analog-label', label), element(document, 'span', 'cw-indicator', '●'));
    bindAnalog(analog, id, kind); controls.append(analog);
    if (id !== 'scroll-wheel') {
      const hot = element(document, 'div', `cw-hotspot cw-${id}-hotspot`);
      hot.append(element(document, 'span', 'cw-indicator', '●'));
      bindAnalog(hot, id, kind); hotspots.append(hot);
    }
  }
  function cancelAll(event) {
    for (const key of [...activeInputs.keys()]) releaseInput(key, event, true);
    for (const {held, id} of keyboardHolds.values()) {
      if (held.size) {held.clear(); emit(id, 'joystick', 'cancel', {x: 0, y: 0}, event, 'creator-2d-fallback');}
    }
    if (drag) {drag = null; if (orbit) orbit.enabled = true;}
    for (const controlId of Object.keys(CONTROL_LABELS)) setControlState({controlId, active: false});
    for (const node of uiByControl.get('joystick') || []) {node.style.setProperty('--cw-x', '0px'); node.style.setProperty('--cw-y', '0px');}
    // Cancellation is deliberately separate from trusted action dispatch. It may
    // only stop upstream holds/timers, never start an input or perform an action.
    onCancel({reason: event?.type || 'viewer-reset'});
  }
  listen(window, 'blur', cancelAll);
  listen(document, 'visibilitychange', event => {if (document.hidden) cancelAll(event);});

  function dispose3D() {
    if (frame) {window.cancelAnimationFrame(frame); frame = 0;}
    resizeObserver?.disconnect(); resizeObserver = null;
    orbit?.dispose(); orbit = null;
    const geometries = new Set();
    scene?.traverse(object => {
      if (object.geometry) geometries.add(object.geometry);
      for (const material of Array.isArray(object.material) ? object.material : object.material ? [object.material] : []) {
        disposeMaterials.add(material);
        for (const value of Object.values(material)) if (value?.isTexture) disposeTextures.add(value);
      }
    });
    for (const geometry of geometries) geometry.dispose();
    for (const material of disposeMaterials) material.dispose();
    for (const texture of disposeTextures) {texture.dispose(); texture.source?.data?.close?.();}
    disposeMaterials.clear(); disposeTextures.clear(); lightsByControl.clear();
    suppressContextLoss = true;
    renderer?.dispose(); renderer = null; scene = null; model = null;
    glContext?.getExtension('WEBGL_lose_context')?.loseContext(); glContext = null;
  }
  function fallback(message) {
    cancelAll();
    mode = '2d'; canvas.hidden = true; poster.hidden = false; hotspots.hidden = false;
    dispose3D(); report('fallback', `2D reference controls · ${message}`);
  }
  listen(canvas, 'webglcontextlost', event => {if (suppressContextLoss) return; event.preventDefault(); cancelAll(event); controller.abort(); fallback('WebGL context lost. The original poster and local controls remain available.');});

  async function loadModel() {
    let gl;
    try {gl = canvas.getContext('webgl2', {alpha: true, antialias: true, powerPreference: 'default'}); glContext = gl;} catch (_) { /* Capability fallback below. */ }
    if (!gl) {fallback('WebGL2 is unavailable. No 3D model was downloaded; this is not a 3D simulation.'); return false;}
    if (gl.getParameter(gl.MAX_TEXTURE_SIZE) < CREATOR_MODEL.texturePixels) {
      fallback('This GPU cannot preserve the original 8192 px textures. No lower-resolution substitute was loaded.'); return false;
    }
    if (!window.crypto?.subtle) {fallback('Secure SHA-256 verification is unavailable. Serve this page over HTTPS or localhost.'); return false;}
    report('loading', '2D controls remain available · loading the verified original 26.3 MB model with 8K textures…');
    try {
      const response = await window.fetch(modelHref, {signal: controller.signal, credentials: 'same-origin', redirect: 'error', referrerPolicy: 'no-referrer'});
      if (!response.ok) throw new Error(`Model response ${response.status}`);
      const buffer = await readOriginalModelResponse(response);
      if (destroyed || controller.signal.aborted) return false;
      const doc = inspectCreatorGLB(buffer);
      const sha = Array.from(new Uint8Array(await window.crypto.subtle.digest('SHA-256', buffer)), x => x.toString(16).padStart(2, '0')).join('');
      if (sha !== CREATOR_MODEL.sha256) throw new Error('Original model SHA-256 mismatch.');
      const [three, {GLTFLoader}, {OrbitControls}] = await Promise.all([import('./vendor/three.module.js'), import('./vendor/loaders/GLTFLoader.js'), import('./vendor/controls/OrbitControls.js')]);
      if (destroyed || controller.signal.aborted) return false;
      THREE = three;
      renderer = new THREE.WebGLRenderer({canvas, context: gl, antialias: true, alpha: true});
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.15;
      const manager = new THREE.LoadingManager();
      // Only embedded image blobs may be requested after the original is verified.
      manager.setURLModifier(url => {if (!url.startsWith('blob:')) throw new Error('Non-embedded GLB resource blocked.'); return url;});
      const result = await new GLTFLoader(manager).parseAsync(buffer, '');
      scene = new THREE.Scene(); model = result.scene; scene.add(model);
      if (destroyed || controller.signal.aborted) {dispose3D(); return false;}
      scene.background = new THREE.Color(0x1b252a);
      scene.add(new THREE.HemisphereLight(0xe4f6ff, 0x36333d, 2.5));
      for (const [position, intensity, color] of [[[-2, 4, -3], 3.8, 0xf6f5ff], [[3, 2, 1], 3.0, 0xa5ddff], [[-1, 1, 4], 2.6, 0xffe6ca]]) {
        const light = new THREE.DirectionalLight(color, intensity); light.position.set(...position); scene.add(light);
      }
      model.updateWorldMatrix(true, true);
      const bounds = new THREE.Box3().setFromObject(model), center = bounds.getCenter(new THREE.Vector3()), size = bounds.getSize(new THREE.Vector3());
      const radius = Math.max(size.x, size.y, size.z);
      camera = new THREE.PerspectiveCamera(36, 1, radius / 100, radius * 100);
      camera.position.copy(center).add(new THREE.Vector3(-1.3, 1.05, -1.6).multiplyScalar(radius));
      camera.lookAt(center);
      orbit = new OrbitControls(camera, canvas); orbit.target.copy(center); orbit.enableDamping = false;
      orbit.minDistance = radius * 0.65; orbit.maxDistance = radius * 6; orbit.update();
      orbit.addEventListener('change', requestRender);
      model.traverse(object => {
        const association = result.parser.associations.get(object);
        const name = association?.nodes === undefined ? null : doc.nodes[association.nodes]?.name;
        const id = name ? controlForNodeName(name) : null;
        if (id) object.traverse(child => {
          child.userData.creatorControl = id;
          if (!child.isMesh) return;
          const originals = Array.isArray(child.material) ? child.material : [child.material];
          const copies = originals.map(material => {
            disposeMaterials.add(material);
            const copy = material.clone();
            if (copy.emissive) {
              if (!lightsByControl.has(id)) lightsByControl.set(id, []);
              lightsByControl.get(id).push({material: copy, color: copy.emissive.clone(), intensity: copy.emissiveIntensity});
            }
            return copy;
          });
          child.material = Array.isArray(child.material) ? copies : copies[0];
        });
      });
      if ([...Object.keys(CONTROL_LABELS)].some(id => !lightsByControl.has(id))) throw new Error('Original control nodes were not all mapped.');
      raycaster = new THREE.Raycaster();
      function hit(event) {
        if (!model || !camera) return null;
        const rect = canvas.getBoundingClientRect();
        raycaster.setFromCamera(new THREE.Vector2((event.clientX - rect.left) / rect.width * 2 - 1, -(event.clientY - rect.top) / rect.height * 2 + 1), camera);
        // The nearest real mesh must be a mapped control; no through-shell picking.
        const nearest = raycaster.intersectObject(model, true)[0];
        return nearest?.object.userData.creatorControl || null;
      }
      listen(canvas, 'pointerdown', event => {
        if (!event.isTrusted || event.button !== 0 || drag) return;
        const id = hit(event); if (!id) return;
        event.preventDefault(); event.stopImmediatePropagation(); orbit.enabled = false;
        canvas.setPointerCapture(event.pointerId);
        const kind = id === 'joystick' ? 'joystick' : ['encoder', 'scroll-wheel'].includes(id) ? 'encoder' : 'button';
        drag = {id, kind, x: event.clientX, y: event.clientY, last: 0, pointerId: event.pointerId};
        activeInputs.set(`p${event.pointerId}`, {id, kind, target: canvas, pointerId: event.pointerId, source: 'creator-3d'});
        if (kind === 'button') emit(id, kind, 'press', 1, event, 'creator-3d');
        else if (kind === 'joystick') emit(id, kind, 'start', {x: 0, y: 0}, event, 'creator-3d');
        else setControlState({controlId: id, active: true});
      }, {capture: true});
      listen(canvas, 'pointermove', event => {
        if (!drag || drag.pointerId !== event.pointerId || !event.isTrusted) return;
        event.preventDefault(); event.stopImmediatePropagation();
        if (drag.kind === 'joystick') emit(drag.id, drag.kind, 'move', normalizedJoystick((event.clientX - drag.x) / 45, (drag.y - event.clientY) / 45), event, 'creator-3d');
        if (drag.kind === 'encoder') {
          const tick = Math.trunc((event.clientX - drag.x + drag.y - event.clientY) / 12);
          if (tick !== drag.last) {emit(drag.id, drag.kind, 'change', tick - drag.last, event, 'creator-3d'); drag.last = tick;}
        }
      }, {capture: true});
      for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) listen(canvas, name, event => {
        if (drag?.pointerId !== event.pointerId) return;
        event.stopImmediatePropagation(); drag = null;
        releaseInput(`p${event.pointerId}`, event, name !== 'pointerup'); if (orbit) orbit.enabled = true;
      }, {capture: true});
      listen(canvas, 'wheel', event => {
        if (!event.isTrusted || !event.deltaY) return;
        const id = hit(event); if (!['encoder', 'scroll-wheel'].includes(id)) return;
        event.preventDefault(); event.stopImmediatePropagation(); emit(id, 'encoder', 'change', Math.sign(event.deltaY), event, 'creator-3d');
      }, {capture: true, passive: false});
      function resize() {
        if (!renderer) return;
        const width = Math.max(stage.clientWidth, 240), height = Math.max(Math.round(width * 2 / 3), 180);
        renderer.setSize(width, height, false); camera.aspect = width / height; camera.updateProjectionMatrix(); requestRender();
      }
      if (window.ResizeObserver) {resizeObserver = new window.ResizeObserver(resize); resizeObserver.observe(stage);}
      else listen(window, 'resize', resize);
      mode = '3d'; poster.hidden = true; hotspots.hidden = true; canvas.hidden = false;
      for (const [controlId, active] of state) setControlState({controlId, active});
      resize(); requestRender();
      report('ready', 'Real WebGL 3D · verified original geometry and 8192 px textures. Drag background to orbit; click the actual controls.');
      return true;
    } catch (error) {
      if (!destroyed) fallback(`3D could not be loaded (${String(error.message).slice(0, 180)}). The local 2D controls still work.`);
      return false;
    }
  }
  function destroy() {
    if (destroyed) return;
    cancelAll();
    destroyed = true; controller.abort();
    for (const remove of listeners) remove();
    for (const input of activeInputs.values()) if (input.target?.hasPointerCapture?.(input.pointerId)) input.target.releasePointerCapture(input.pointerId);
    activeInputs.clear(); drag = null;
    for (const timer of timers.values()) window.clearTimeout(timer);
    timers.clear(); dispose3D(); root.remove();
  }
  return {destroy, setControlState, ready: loadModel()};
}
