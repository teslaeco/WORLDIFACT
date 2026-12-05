(function (root) {
  'use strict';
  const allowedTypes = new Set(['text', 'search', 'url', 'tel', 'password']);
  const segmenter = new Intl.Segmenter(undefined, {granularity: 'grapheme'});
  function boundaries(text) { return [0, ...Array.from(segmenter.segment(text), item => item.index + item.segment.length)]; }
  const previous = (points, index) => [...points].reverse().find(point => point < index) ?? 0;
  const next = (points, index) => points.find(point => point > index) ?? points.at(-1);
  const floor = (points, index) => [...points].reverse().find(point => point <= index) ?? 0;
  const ceil = (points, index) => points.find(point => point >= index) ?? points.at(-1);
  function planEdit(text, start, end, key, inserted = '', shift = false, direction = 'none') {
    const points = boundaries(text);
    start = Math.max(0, Math.min(text.length, start)); end = Math.max(start, Math.min(text.length, end));
    if (key === 'Insert') return {start, end, replacement: inserted, inputType: 'insertText'};
    if (key === 'Enter') return {start, end, replacement: '\n', inputType: 'insertLineBreak'};
    if (key === 'Backspace' || key === 'Delete') {
      const from = start === end ? key === 'Backspace' ? previous(points, start) : floor(points, start) : floor(points, start);
      const to = start === end ? key === 'Delete' ? next(points, end) : ceil(points, end) : ceil(points, end);
      return {start: from, end: to, replacement: '', inputType: key === 'Backspace' ? 'deleteContentBackward' : 'deleteContentForward'};
    }
    const anchor = direction === 'backward' ? end : start;
    let focus = direction === 'backward' ? start : end;
    if (key === 'ArrowLeft') focus = !shift && start !== end ? start : previous(points, focus);
    else if (key === 'ArrowRight') focus = !shift && start !== end ? end : next(points, focus);
    else if (['Home', 'End', 'ArrowUp', 'ArrowDown'].includes(key)) {
      const lineStart = focus === 0 ? 0 : text.lastIndexOf('\n', focus - 1) + 1;
      const foundEnd = text.indexOf('\n', focus), lineEnd = foundEnd === -1 ? text.length : foundEnd;
      if (key === 'Home') focus = lineStart;
      else if (key === 'End') focus = lineEnd;
      else {
        const column = boundaries(text.slice(lineStart, focus)).length - 1;
        if (key === 'ArrowUp') {
          if (lineStart === 0) focus = 0;
          else { const aboveStart = lineStart < 2 ? 0 : text.lastIndexOf('\n', lineStart - 2) + 1, above = boundaries(text.slice(aboveStart, lineStart - 1)); focus = aboveStart + above[Math.min(column, above.length - 1)]; }
        } else if (lineEnd === text.length) focus = text.length;
        else { const belowStart = lineEnd + 1, belowEnd = text.indexOf('\n', belowStart), below = boundaries(text.slice(belowStart, belowEnd < 0 ? text.length : belowEnd)); focus = belowStart + below[Math.min(column, below.length - 1)]; }
      }
    } else return null;
    if (!shift) return {start: focus, end: focus, direction: 'none'};
    return {start: Math.min(anchor, focus), end: Math.max(anchor, focus), direction: focus < anchor ? 'backward' : 'forward'};
  }
  function editable(target) {
    return Boolean(target && target.isConnected && !target.disabled && !target.readOnly &&
      (target.tagName === 'TEXTAREA' || target.tagName === 'INPUT' && allowedTypes.has(target.type)) &&
      Number.isInteger(target.selectionStart) && Number.isInteger(target.selectionEnd));
  }
  function sensitive(target) {
    return target.type === 'password' || /(?:current-password|new-password|one-time-code|cc-number|cc-csc)/i.test(target.getAttribute?.('autocomplete') || '') || target.hasAttribute?.('data-worldifact-sensitive');
  }
  function description(target) {
    if (!target || !target.isConnected) return 'No page target';
    if (sensitive(target)) return 'Protected field · contents never displayed';
    return target.tagName === 'INPUT' ? 'INPUT · ' + target.type : String(target.tagName || 'Page element');
  }
  function dispatch(target, type, inputType, data, cancelable) {
    const EventClass = target.ownerDocument.defaultView.InputEvent;
    return target.dispatchEvent(new EventClass(type, {bubbles: true, composed: true, cancelable, inputType, data}));
  }
  function applyKeyUnsafe(target, {key, text = '', shift = false}) {
    if (target?.tagName === 'INPUT' && target.type === 'email' && target.isConnected && !target.disabled && !target.readOnly) {
      const doc = target.ownerDocument; target.focus({preventScroll: true});
      if (doc.activeElement !== target || !target.isConnected || target.disabled || target.readOnly || target.type !== 'email') return {ok: false, reason: 'Choose the field again.'};
      const command = {Insert: 'insertText', Backspace: 'delete', Delete: 'forwardDelete'}[key];
      const ok = command ? Boolean(doc.execCommand?.(command, false, key === 'Insert' ? text : undefined)) : false;
      return {ok, kind: 'native-edit', reason: ok ? undefined : 'This email-field edit needs the native keyboard. Enter never submits.'};
    }
    if (!editable(target)) return {ok: false, reason: 'Choose a writable text/search/url/tel field or textarea. Rich editors, email and number need their native keyboard.'};
    const doc = target.ownerDocument;
    const start = target.selectionStart, end = target.selectionEnd, direction = target.selectionDirection;
    target.focus({preventScroll: true});
    if (doc.activeElement !== target) return {ok: false, reason: 'The page did not keep focus on the chosen field.'};
    target.setSelectionRange(start, end, direction);
    if (key === 'Enter' && target.tagName !== 'TEXTAREA') return {ok: false, reason: 'Enter never submits a form. Use the page button yourself.'};
    const protectedField = sensitive(target);
    if (protectedField) {
      // Do not access target.value, textContent, outerHTML, FormData or selected text here.
      if (key === 'Home' || key === 'End') { const position = key === 'Home' ? 0 : 2147483647; target.setSelectionRange(position, position); return {ok: true, kind: 'selection'}; }
      if (key.startsWith('Arrow')) return {ok: false, reason: 'Protected-field arrows require the native keyboard; Home/End and native deletion remain available.'};
      if (key === 'Insert' && target.maxLength >= 0) {
        const ok = Boolean(doc.execCommand?.('insertText', false, text));
        return {ok, kind: 'native-edit', reason: ok ? undefined : 'A length-limited protected field requires native typing. Its value was not read.'};
      }
      if ((key === 'Backspace' || key === 'Delete') && start === end) {
        // Native editor performs Unicode-aware deletion without reading the secret.
        const ok = Boolean(doc.execCommand?.(key === 'Backspace' ? 'delete' : 'forwardDelete', false));
        return {ok, kind: 'native-edit', reason: ok ? undefined : 'Native deletion was refused. Use your device keyboard.'};
      }
    }
    const ordinaryValue = protectedField ? null : target.value;
    const plan = protectedField ? key === 'Insert' ? {start, end, replacement: text, inputType: 'insertText'} :
      ['Backspace', 'Delete'].includes(key) ? {start, end, replacement: '', inputType: key === 'Backspace' ? 'deleteContentBackward' : 'deleteContentForward'} : null :
      planEdit(ordinaryValue, start, end, key, text, shift, direction);
    if (!plan) return {ok: false, reason: 'This key is not supported for the chosen field.'};
    if (plan.replacement === undefined) { target.setSelectionRange(plan.start, plan.end, plan.direction); return {ok: true, kind: 'selection'}; }
    if (!protectedField && target.maxLength >= 0 && plan.replacement.length > plan.end - plan.start &&
        ordinaryValue.length - (plan.end - plan.start) + plan.replacement.length > target.maxLength)
      return {ok: false, reason: 'This complete character would exceed the field length limit.'};
    // Protected input events deliberately contain no text payload.
    const beforeMaxLength = target.maxLength;
    if (!dispatch(target, 'beforeinput', plan.inputType, protectedField ? null : plan.replacement, true)) return {ok: false, reason: 'The page cancelled this edit.'};
    if (!editable(target) || doc.activeElement !== target || sensitive(target) !== protectedField ||
        target.selectionStart !== start || target.selectionEnd !== end || target.maxLength !== beforeMaxLength) return {ok: false, reason: 'The page changed the target; choose it again.'};
    if (!protectedField && target.value !== ordinaryValue) return {ok: false, reason: 'The page changed the field during this edit.'};
    target.setRangeText(plan.replacement, plan.start, plan.end, 'end');
    dispatch(target, 'input', plan.inputType, protectedField ? null : plan.replacement, false);
    return {ok: true, kind: 'edit'};
  }
  function applyKey(target, operation) {
    try { return applyKeyUnsafe(target, operation); }
    catch { return {ok: false, reason: 'The page refused this edit. Choose the field again or use its native keyboard.'}; }
  }
  const api = {boundaries, planEdit, editable, sensitive, description, applyKey};
  root.WorldifactEditing = api;
  if (typeof module !== 'undefined') module.exports = api;
})(globalThis);
