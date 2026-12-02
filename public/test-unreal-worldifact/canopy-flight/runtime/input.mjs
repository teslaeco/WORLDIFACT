// Standard Gamepad layout only. No device ID or input is persisted or transmitted.
export const DEADZONE = 0.15;
export const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
const finite = value => Number.isFinite(value) ? value : 0;
export function radialStick(x = 0, y = 0, deadzone = DEADZONE) {
  x = clamp(finite(x), -1, 1); y = clamp(finite(y), -1, 1);
  const length = Math.hypot(x, y);
  if (length <= deadzone) return { x: 0, y: 0 };
  const scale = clamp((length - deadzone) / (1 - deadzone), 0, 1) / length;
  return { x: x * scale, y: y * scale };
}
const value = button => clamp(finite(button?.value), 0, 1);
const pressed = button => Boolean(button?.pressed) || value(button) > 0.5;
export function neutralInput(status = 'disconnected') {
  return { turn: 0, climb: 0, cameraX: 0, cameraY: 0, throttleDelta: 0, actions: [], status };
}
export function updateThrottle(throttle, delta, seconds) {
  return clamp(clamp(finite(throttle), 0, 1) + clamp(finite(delta), -1, 1) * clamp(finite(seconds), 0, 0.1) * 0.35, 0, 1);
}
export function mergeFlightInput(keyboard = {}, pad = neutralInput()) {
  return {
    turn: clamp((keyboard.right ? 1 : 0) - (keyboard.left ? 1 : 0) + finite(pad.turn), -1, 1),
    climb: clamp((keyboard.up ? 1 : 0) - (keyboard.down ? 1 : 0) + finite(pad.climb), -1, 1),
  };
}
export class GamepadInput {
  constructor() { this.reset(); }
  reset() { this.index = null; this.id = null; this.previous = null; }
  sample(pads, active = true) {
    if (!active) { this.reset(); return neutralInput('inactive'); }
    const available = Array.from(pads || []).filter(pad => pad?.connected !== false && pad);
    const standard = available.filter(pad => pad.mapping === 'standard');
    const pad = standard.find(pad => pad.index === this.index) || standard[0];
    if (!pad) { this.reset(); return neutralInput(available.length ? 'unsupported-mapping' : 'disconnected'); }
    const buttons = Array.from({ length: 17 }, (_, i) => pressed(pad.buttons?.[i]));
    // Connecting, regaining focus and changing controllers cannot fire held actions.
    const identity = typeof pad.id === 'string' ? pad.id : '';
    const previous = pad.index === this.index && identity === this.id ? this.previous : null;
    const actions = [];
    if (previous) for (const [index, action] of [[0, 'restart'], [1, 'land'], [3, 'camera'], [9, 'pause']]) {
      if (buttons[index] && !previous[index]) actions.push(action);
    }
    this.index = pad.index; this.id = identity; this.previous = buttons;
    const left = radialStick(pad.axes?.[0], pad.axes?.[1]);
    const right = radialStick(pad.axes?.[2], pad.axes?.[3]);
    return {
      turn: clamp(left.x + (buttons[15] ? 1 : 0) - (buttons[14] ? 1 : 0), -1, 1),
      climb: clamp(-left.y + (buttons[12] ? 1 : 0) - (buttons[13] ? 1 : 0), -1, 1),
      cameraX: right.x, cameraY: -right.y,
      throttleDelta: value(pad.buttons?.[7]) - value(pad.buttons?.[6]),
      actions, status: 'standard',
    };
  }
}

// Keyboard aliases and touch pointers own their presses independently.
export class HeldInput {
  constructor() { this.sources = new Map(); }
  set(source, action) { if (['left', 'right', 'up', 'down'].includes(action)) this.sources.set(source, action); }
  release(source) { this.sources.delete(source); }
  clear() { this.sources.clear(); }
  snapshot() { return Object.fromEntries([...this.sources.values()].map(action => [action, true])); }
}
