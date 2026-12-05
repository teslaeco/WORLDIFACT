(function () {
  'use strict';
  if (globalThis.__WORLDIFACT_TOUCH_CONTROL__) {
    globalThis.__WORLDIFACT_TOUCH_CONTROL__.destroy();
    return {enabled: false};
  }
  const Editing = globalThis.WorldifactEditing, {KeyState, PadGesture} = globalThis.WorldifactKeys;
  const keys = new KeyState(), abort = new AbortController();
  const host = document.createElement('div'); host.id = 'worldifact-touch-control';
  const shadow = host.attachShadow({mode: 'closed'});
  const style = new CSSStyleSheet();
  style.replaceSync(`
    :host{all:initial;position:fixed;inset:0;z-index:2147483646;pointer-events:none;color-scheme:dark;font:14px/1.35 system-ui,sans-serif}
    *{box-sizing:border-box}button{font:inherit;color:#f2f7ff;background:#26344a;border:1px solid #53627a;border-radius:9px;min-height:44px;cursor:pointer;touch-action:manipulation}
    button:hover{background:#374a68}button:focus-visible{outline:3px solid #7fffd2;outline-offset:2px}button[aria-pressed=true]{background:#146450;border-color:#76efc8}
    .panel{position:absolute;bottom:12px;left:50%;transform:translateX(-50%);width:min(980px,calc(100vw - 24px));max-height:65dvh;overflow:auto;pointer-events:auto;background:#111b2c;border:1px solid #6b8198;border-radius:20px;box-shadow:0 12px 50px #0009;padding:14px}
    header{display:flex;align-items:center;gap:12px;margin-bottom:8px}header strong{letter-spacing:.13em;color:#93ffd2;font-size:15px}header small{display:block;color:#aab8cf;font-size:11px;letter-spacing:0}header .spacer{flex:1}header button{padding:0 12px}
    .status{color:#c5d5e8;margin:6px 0;font-size:12px;min-height:18px}.target{color:#98d8ff;overflow-wrap:anywhere}.body{display:grid;grid-template-columns:1fr 240px;gap:14px}.keyboard{display:flex;flex-direction:column;gap:5px}.row{display:flex;gap:4px}.row button{min-width:0;flex:1;padding:0 3px}.row .wide{flex:1.6}.row .space{flex:4}.letters button{font-size:17px}
    .pad{height:142px;border:1px solid #608398;border-radius:15px;background:radial-gradient(ellipse at 50% 20%,#284b59,#172638);touch-action:none;display:flex;align-items:center;justify-content:center;text-align:center;padding:20px;color:#b9d1da;user-select:none;outline-offset:3px}
    .pad-controls{display:flex;gap:5px;margin-top:8px;flex-wrap:wrap}.pad-controls button{flex:1;min-width:50px}.limitations{font-size:11px;color:#b8c5d4;margin:8px 0 0}.cursor{position:absolute;width:24px;height:24px;transform:translate(-50%,-50%);border:2px solid #87ffd5;border-radius:50%;box-shadow:0 0 0 2px #142b30;background:#173d3a66;pointer-events:none}.cursor::before,.cursor::after{content:'';position:absolute;background:#fff}.cursor::before{width:12px;height:2px;left:4px;top:9px}.cursor::after{width:2px;height:12px;left:9px;top:4px}
    .minimized .body,.minimized .status,.minimized .limitations{display:none}.minimized{width:min(420px,calc(100vw - 24px))}.minimized header{margin:0}
    @media(max-width:720px){.panel{padding:10px;bottom:6px;width:calc(100vw - 12px)}.body{grid-template-columns:1fr}.touch{display:grid;grid-template-columns:1fr 150px;gap:8px;order:-1}.pad{height:76px;padding:8px}.pad-controls{margin:0}.row{gap:3px}.row button{font-size:13px;border-radius:6px;min-height:44px}.letters button{font-size:16px}.limitations{font-size:10px}header small{max-width:180px}header{gap:5px}header button{padding:0 9px}}
  `);
  shadow.adoptedStyleSheets = [style];
  const panel = document.createElement('section'); panel.className = 'panel'; panel.setAttribute('aria-label', 'WORLDIFACT on-page touch controls');
  // Static authored markup only. Page values, labels and HTML never enter this template.
  panel.innerHTML = `<header><div><strong>WORLDIFACT</strong><small>Touch Control · Sebastian / Planet concept</small></div><span class="spacer"></span><button type="button" data-action="language" aria-label="Switch English or Polish">EN / PL</button><button type="button" data-action="minimize" aria-label="Minimize or expand panel">−</button><button type="button" data-action="close" aria-label="Close touch controls">×</button></header><div class="status target" role="status" aria-live="polite"></div><div class="body"><div class="keyboard"></div><div class="touch"><div class="pad" tabindex="0" role="group" aria-label="DOM pointer touchpad"></div><div class="pad-controls"><button type="button" data-action="click">Left click</button><button type="button" data-action="scroll-mode" aria-pressed="false">Scroll mode</button><button type="button" data-action="scroll-up" aria-label="Scroll up">↑ scroll</button><button type="button" data-action="scroll-down" aria-label="Scroll down">↓ scroll</button></div></div></div><div class="status message" role="status" aria-live="polite"></div><p class="limitations"></p>`;
  const cursor = document.createElement('div'); cursor.className = 'cursor'; cursor.setAttribute('aria-hidden', 'true');
  shadow.append(cursor, panel); document.documentElement.append(host);
  const keyboard = shadow.querySelector('.keyboard'), pad = shadow.querySelector('.pad'), gesture = new PadGesture();
  const message = shadow.querySelector('.message'), targetPreview = shadow.querySelector('.target');
  let target = document.activeElement?.tagName !== 'BODY' ? document.activeElement : null, savedSelection = null, scrollMode = false;
  let pointer = {x: innerWidth / 2, y: Math.min(innerHeight * .25, 180)};
  const on = (element, event, handler, options = {}) => element.addEventListener(event, handler, {...options, signal: abort.signal});
  const say = text => { message.textContent = text; };
  function updateTarget() { targetPreview.textContent = (keys.language === 'pl' ? 'Cel: ' : 'Target: ') + Editing.description(target); }
  function saveSelection() {
    if (target && document.activeElement === target && Number.isInteger(target.selectionStart))
      savedSelection = [target.selectionStart, target.selectionEnd, target.selectionDirection];
  }
  function focusTarget() {
    try {
    if (!target?.isConnected || !target.getClientRects().length) return false;
    const expected = target, remembered = savedSelection;
    expected.focus?.({preventScroll: true});
    if (document.activeElement !== expected) return false;
    if (remembered && Editing.editable(expected)) expected.setSelectionRange(...remembered);
    return true;
    } catch { return false; }
  }
  function updateCursor() { pointer.x = Math.max(1, Math.min(innerWidth - 2, pointer.x)); pointer.y = Math.max(1, Math.min(innerHeight - 2, pointer.y)); cursor.style.left = pointer.x + 'px'; cursor.style.top = pointer.y + 'px'; }
  function pageAtPointer() {
    const element = document.elementFromPoint(pointer.x, pointer.y);
    if (!element || element === host || element.tagName === 'IFRAME') { say('Choose an exposed page element. Panel and iframe control are excluded.'); return null; }
    return element;
  }
  function clickPage() {
    const element = pageAtPointer(); if (!element) return;
    const focusable = element.closest('input,textarea,button,select,a[href],[tabindex]');
    target = focusable || element; savedSelection = null;
    target.focus?.({preventScroll: true});
    for (const type of ['mousedown', 'mouseup', 'click']) element.dispatchEvent(new MouseEvent(type, {bubbles: true, cancelable: true, composed: true, button: 0, buttons: type === 'mousedown' ? 1 : 0, clientX: pointer.x, clientY: pointer.y, view: window}));
    saveSelection(); updateTarget(); say('DOM click sent. Some pages require a physical trusted pointer.');
  }
  function scrollPage(amount) {
    let element = pageAtPointer(); if (!element) return;
    while (element && element !== document.documentElement) {
      const css = getComputedStyle(element);
      if (/(auto|scroll)/.test(css.overflowY) && element.scrollHeight > element.clientHeight) { element.scrollBy({top: amount, behavior: 'instant'}); return; }
      element = element.parentElement;
    }
    window.scrollBy({top: amount, behavior: 'instant'});
  }
  function tabTarget(backward) {
    const candidates = [...document.querySelectorAll('input,textarea,select,button,a[href],[tabindex]')]
      .filter(el => el !== host && el.tabIndex >= 0 && !el.disabled && el.getClientRects().length && el.tagName !== 'IFRAME' && !el.closest('[inert]'))
      .map((el, order) => ({el, order})).sort((a, b) => (a.el.tabIndex || Infinity) - (b.el.tabIndex || Infinity) || a.order - b.order).map(item => item.el);
    if (!candidates.length) return say('No visible page focus target.');
    const index = candidates.indexOf(target), next = index < 0 ? backward ? candidates.length - 1 : 0 : (index + (backward ? -1 : 1) + candidates.length) % candidates.length;
    target = candidates[next]; savedSelection = null; target.focus(); saveSelection(); updateTarget();
  }
  function performKey(key, text) {
    if (key === 'Shift') keys.toggleShift();
    else if (key === 'Caps') keys.toggleCaps();
    else if (key === 'Tab') tabTarget(keys.shift);
    else {
      if (!focusTarget()) return say('Choose a visible page field first.');
      const result = Editing.applyKey(target, {key, text, shift: keys.shift});
      say(result.ok ? result.kind === 'native-edit' ? keys.language === 'pl' ? 'Wysłano natywne polecenie edycji. Sprawdź wynik samodzielnie.' : 'Native editing command sent. Check the result yourself.' : keys.language === 'pl' ? 'Gotowe — zawartość pozostaje dostępna stronie, nie jest zapisywana przez WORLDIFACT.' : 'Done — content remains available to the page; WORLDIFACT does not store it.' : result.reason);
      if (result.ok && key === 'Insert') keys.consume();
      saveSelection();
    }
    renderKeyboard();
  }
  function keyButton(label, key, text, className = '') {
    const button = document.createElement('button'); button.type = 'button'; button.textContent = label; button.className = className;
    button.dataset.key = key; if (text !== undefined) button.dataset.text = text;
    if (key === 'Shift' || key === 'Caps') button.setAttribute('aria-pressed', String(keys[key.toLowerCase()]));
    button.setAttribute('aria-label', key === 'Insert' ? text === ' ' ? 'Space' : label : key);
    return button;
  }
  function row(items, letters = false) { const element = document.createElement('div'); element.className = 'row' + (letters ? ' letters' : ''); element.append(...items); keyboard.append(element); }
  function renderKeyboard() {
    keyboard.replaceChildren();
    row(Array.from('1234567890').map((base, i) => {const char = keys.character(base, '!@#$%^&*()'[i]); return keyButton(char, 'Insert', char);}));
    for (const letters of ['qwertyuiop', 'asdfghjkl', 'zxcvbnm']) row(Array.from(letters).map(base => {const char = keys.character(base); return keyButton(char, 'Insert', char);}), true);
    if (keys.language === 'pl') row(Array.from('ąęłóśćżźń').map(base => {const char = keys.character(base); return keyButton(char, 'Insert', char);}), true);
    const symbolButtons = [['-', '_'], ['=', '+'], ['[', '{'], [']', '}'], [';', ':'], ["'", '"'], [',', '<'], ['.', '>'], ['/', '?'], ['\\', '|'], ['`', '~']].map(([base, shifted]) => {const char = keys.character(base, shifted); return keyButton(char, 'Insert', char);});
    if (innerWidth < 480) {row(symbolButtons.slice(0, 6)); row(symbolButtons.slice(6));} else row(symbolButtons);
    row([keyButton('Shift', 'Shift'), keyButton('Caps', 'Caps'), keyButton('Tab', 'Tab'), keyButton(keys.language === 'pl' ? 'Spacja' : 'Space', 'Insert', ' ', 'space'), keyButton('⌫', 'Backspace'), keyButton('Del', 'Delete'), keyButton('Enter', 'Enter')]);
    row([keyButton('Home', 'Home'), keyButton('←', 'ArrowLeft'), keyButton('↑', 'ArrowUp'), keyButton('↓', 'ArrowDown'), keyButton('→', 'ArrowRight'), keyButton('End', 'End')]);
    pad.textContent = keys.language === 'pl' ? scrollMode ? 'Przesuwaj: przewijanie strony' : 'Przesuwaj: kursor DOM · stuknij: klik' : scrollMode ? 'Drag to scroll the page' : 'Drag: DOM pointer · tap: click';
    shadow.querySelector('.limitations').textContent = keys.language === 'pl' ? 'Tylko widoczna strona. Bez paska przeglądarki, systemowego kursora i iframe. Enter nie wysyła formularza. Beta.' : 'Visible page only. No browser chrome, system cursor or iframe control. Enter never submits. Beta.';
    updateTarget();
  }
  on(document, 'focusin', event => { if (!event.composedPath().includes(host)) { target = event.target; savedSelection = null; saveSelection(); updateTarget(); } }, {capture: true});
  on(document, 'selectionchange', saveSelection);
  on(panel, 'pointerdown', event => { if (event.isTrusted && event.target.closest('button')) { saveSelection(); event.preventDefault(); } });
  on(keyboard, 'click', event => { const button = event.target.closest('button'); if (!event.isTrusted || !button) return; const position = [...keyboard.querySelectorAll('button')].indexOf(button); performKey(button.dataset.key, button.dataset.text); if (event.detail === 0) keyboard.querySelectorAll('button')[position]?.focus({preventScroll: true}); });
  on(panel, 'click', event => {
    const button = event.target.closest('[data-action]'); if (!event.isTrusted || !button) return;
    const action = button.dataset.action;
    if (action === 'close') destroy();
    else if (action === 'minimize') {panel.classList.toggle('minimized'); button.textContent = panel.classList.contains('minimized') ? '+' : '−';}
    else if (action === 'language') {keys.toggleLanguage(); renderKeyboard();}
    else if (action === 'click') clickPage();
    else if (action === 'scroll-mode') {scrollMode = !scrollMode; gesture.cancel(); button.setAttribute('aria-pressed', String(scrollMode)); renderKeyboard();}
    else if (action === 'scroll-up') scrollPage(-180);
    else if (action === 'scroll-down') scrollPage(180);
  });
  on(pad, 'pointerdown', event => { if (!event.isTrusted) return; event.preventDefault(); saveSelection(); if (gesture.begin(event.pointerId, event.clientX, event.clientY, performance.now())) pad.setPointerCapture(event.pointerId); });
  on(pad, 'pointermove', event => { if (!event.isTrusted) return; const delta = gesture.move(event.pointerId, event.clientX, event.clientY); if (!delta) return; event.preventDefault(); if (scrollMode) scrollPage(-delta.y * 2); else {pointer.x += delta.x * 1.5; pointer.y += delta.y * 1.5; updateCursor();} });
  on(pad, 'pointerup', event => { if (!event.isTrusted) return; const tap = gesture.end(event.pointerId, performance.now()); if (pad.hasPointerCapture(event.pointerId)) pad.releasePointerCapture(event.pointerId); if (tap && !scrollMode) clickPage(); });
  for (const type of ['pointercancel', 'lostpointercapture']) on(pad, type, () => gesture.cancel());
  pad.setAttribute('aria-label', 'DOM pointer touchpad. Arrows move; Space clicks; Page Up and Page Down scroll.');
  on(pad, 'keydown', event => {
    if (!event.isTrusted) return;
    const movements = {ArrowLeft: [-12, 0], ArrowRight: [12, 0], ArrowUp: [0, -12], ArrowDown: [0, 12]};
    if (movements[event.key]) {event.preventDefault(); const [x,y] = movements[event.key]; pointer.x += x; pointer.y += y; updateCursor();}
    else if (event.code === 'Space') {event.preventDefault(); clickPage(); pad.focus({preventScroll: true});}
    else if (event.key === 'PageUp' || event.key === 'PageDown') {event.preventDefault(); scrollPage(event.key === 'PageUp' ? -180 : 180);}
  });
  on(window, 'blur', () => {gesture.cancel(); keys.shift = false; renderKeyboard();});
  on(window, 'resize', updateCursor);
  function destroy() { abort.abort(); gesture.cancel(); focusTarget(); target = null; savedSelection = null; host.remove(); delete globalThis.__WORLDIFACT_TOUCH_CONTROL__; }
  globalThis.__WORLDIFACT_TOUCH_CONTROL__ = {destroy};
  saveSelection(); renderKeyboard(); updateCursor(); say('WORLDIFACT does not store or send typed text. Entered content remains available to the page. Minimize to choose another field.');
  return {enabled: true};
})();
