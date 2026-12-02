(function (root) {
  'use strict';
  class KeyState {
    constructor() { this.shift = false; this.caps = false; this.language = 'en'; }
    toggleShift() { this.shift = !this.shift; }
    toggleCaps() { this.caps = !this.caps; }
    toggleLanguage() { this.language = this.language === 'en' ? 'pl' : 'en'; }
    character(base, shifted) {
      return /^\p{L}$/u.test(base) ? (this.shift !== this.caps ? base.toLocaleUpperCase('pl-PL') : base) : this.shift && shifted !== undefined ? shifted : base;
    }
    consume() { this.shift = false; }
  }
  class PadGesture {
    constructor() { this.cancel(); }
    begin(id, x, y, now) { if (this.pointer !== null) { this.cancel(); return false; } this.pointer = id; this.x = x; this.y = y; this.distance = 0; this.started = now; return true; }
    move(id, x, y) { if (id !== this.pointer) return null; const delta = {x: x - this.x, y: y - this.y}; this.x = x; this.y = y; this.distance += Math.hypot(delta.x, delta.y); return delta; }
    end(id, now) { if (id !== this.pointer) return false; const tap = this.distance < 7 && now - this.started < 400; this.cancel(); return tap; }
    cancel() { this.pointer = null; this.distance = 0; }
  }
  const api = {KeyState, PadGesture}; root.WorldifactKeys = api;
  if (typeof module !== 'undefined') module.exports = api;
})(globalThis);
