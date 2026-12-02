// Pure gameplay logic for the isolated seated-pilot preview. Not an aerodynamic solver.
import {clamp, updateThrottle} from './input.mjs';

export const FIXED_SECONDS = 1 / 120;
export const MAX_FRAME_GAP_SECONDS = .5;
export const CLIMB_CEILING_AGL = 230;
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = t => t * t * (3 - 2 * t);

export class FixedStepClock {
  constructor() { this.reset(); }
  reset() { this.last = null; this.accumulator = 0; this.wasActive = false; }
  advance(now, active, step) {
    if (!Number.isFinite(now)) { this.reset(); return {steps: 0, seconds: 0, interrupted: true}; }
    const delta = this.last === null ? 0 : (now - this.last) / 1000;
    this.last = now;
    if (!active) { this.accumulator = 0; this.wasActive = false; return {steps: 0, seconds: delta >= 0 && delta <= MAX_FRAME_GAP_SECONDS ? delta : 0, interrupted: false}; }
    if (!this.wasActive) { this.wasActive = true; this.accumulator = 0; return {steps: 0, seconds: 0, interrupted: false}; }
    if (delta < 0 || delta > MAX_FRAME_GAP_SECONDS) {
      this.accumulator = 0; this.wasActive = false;
      return {steps: 0, seconds: 0, interrupted: true};
    }
    this.accumulator += delta;
    let steps = 0;
    // At most 60 tiny steps for a 500 ms frame; a longer stall never becomes catch-up time.
    while (this.accumulator + 1e-12 >= FIXED_SECONDS) {
      step(FIXED_SECONDS); this.accumulator -= FIXED_SECONDS; steps++;
    }
    this.accumulator = Math.max(0, this.accumulator);
    return {steps, seconds: delta, interrupted: false};
  }
}

export function restartFlight(state) {
  if (!state.ready || state.paused || state.phase === 6 || state.phase === 7) return false;
  Object.assign(state, {phase: 6, day: 1, x: 0, z: -54, y: 30, heading: Math.PI,
    speed: 17, bank: 0, flight: 0, throttle: .65, gate: 0, landing: null, finishReason: null});
  return true;
}

export function startLanding(state) {
  if (!state.ready || state.paused || state.phase !== 6 || state.flight < 3) return false;
  state.landing = {x: state.x, z: state.z, y: state.y, elapsed: 0,
    duration: clamp(Math.hypot(state.x, state.z + 54) / 27, 13, 28)};
  state.phase = 7;
  return true;
}

export function segmentDistance(point, start, end) {
  const delta = end.map((value, i) => value - start[i]);
  const length2 = delta.reduce((sum, value) => sum + value * value, 0);
  const t = length2 ? clamp(delta.reduce((sum, value, i) => sum + (point[i] - start[i]) * value, 0) / length2, 0, 1) : 0;
  return Math.hypot(...point.map((value, i) => value - start[i] - delta[i] * t));
}

// Point clearance against the existing analytic height field, sampled every <=25 cm.
// This does not claim capsule/wing/propeller collision or collision against buildings.
export function groundContact(start, end, terrainHeight) {
  const clearance = t => lerp(start.y, end.y, t) - terrainHeight(lerp(start.x, end.x, t), lerp(start.z, end.z, t));
  if (clearance(0) <= 0) return {fraction: 0, x: start.x, z: start.z};
  const slices = Math.max(1, Math.ceil(Math.hypot(end.x - start.x, end.y - start.y, end.z - start.z) / .25));
  for (let i = 1; i <= slices; i++) {
    let high = i / slices;
    if (clearance(high) > 0) continue;
    let low = (i - 1) / slices;
    for (let j = 0; j < 20; j++) { const middle = (low + high) / 2; if (clearance(middle) > 0) low = middle; else high = middle; }
    return {fraction: high, x: lerp(start.x, end.x, high), z: lerp(start.z, end.z, high)};
  }
  return null;
}

function finish(state, reason) {
  state.y = 0; state.speed = 0; state.bank = 0; state.landing = null;
  state.finishReason = reason; state.phase = state.day === 1 ? 8 : 9;
  if (reason === 'landed') { state.landings++; state.score += 150; }
  return {type: reason, phase: state.phase};
}

export function stepFlight(state, controls, dt, {terrainHeight, gates = []}) {
  if (!state.ready || state.paused || !Number.isFinite(dt) || dt <= 0) return [];
  state.time += dt;
  if (state.phase !== 6 && state.phase !== 7) return [];
  const events = [], start = {x: state.x, z: state.z, y: terrainHeight(state.x, state.z) + state.y};
  state.flight += dt;
  let end, landingComplete = false;
  if (state.phase === 6) {
    const turn = clamp(Number.isFinite(controls.turn) ? controls.turn : 0, -1, 1);
    const climb = clamp(Number.isFinite(controls.climb) ? controls.climb : 0, -1, 1);
    state.throttle = updateThrottle(state.throttle, controls.throttleDelta, dt);
    state.speed = lerp(state.speed, 11 + state.throttle * 10 + climb * 1.5, 1 - Math.exp(-dt * .8));
    state.bank = lerp(state.bank, -turn * .48, 1 - Math.exp(-dt * 3));
    state.heading += turn * dt * .55;
    const verticalRate = state.flight < 5 ? 4.6 : climb * 7 + .25 * Math.sin(state.time * .35);
    // The existing 230 m AGL ceiling limits climb only; a falling ground surface
    // must not teleport the pilot downward or drag its absolute altitude with it.
    const rise = verticalRate > 0 ? Math.min(verticalRate * dt, Math.max(0, CLIMB_CEILING_AGL - state.y)) : verticalRate * dt;
    end = {x: state.x + Math.sin(state.heading) * state.speed * dt,
      z: state.z - Math.cos(state.heading) * state.speed * dt,
      y: start.y + rise};
    if (Math.hypot(end.x, end.z) > 900) {
      const desiredHeading = Math.atan2(-end.x, end.z);
      state.heading += Math.atan2(Math.sin(desiredHeading - state.heading), Math.cos(desiredHeading - state.heading)) * dt * .5;
    }
  } else {
    const landing = state.landing;
    if (!landing) throw new Error('Approach phase requires landing state');
    landing.elapsed += dt;
    const t = clamp(landing.elapsed / landing.duration, 0, 1), s = smooth(t);
    end = {x: lerp(landing.x, 0, s), z: lerp(landing.z, -54, s)};
    // Existing assisted approach deliberately follows terrain; free flight does not.
    end.y = terrainHeight(end.x, end.z) + landing.y * (1 - t * t);
    if (t < .97 && Math.hypot(end.x - state.x, end.z - state.z) > 1e-10)
      state.heading = Math.atan2(end.x - state.x, -(end.z - state.z));
    state.bank = lerp(state.bank, 0, 1 - Math.exp(-dt * 3));
    state.speed = lerp(17, 0, t * t);
    landingComplete = t === 1;
  }
  const contact = groundContact(start, end, terrainHeight);
  const moved = contact ? {x: contact.x, z: contact.z, y: terrainHeight(contact.x, contact.z)} : end;
  state.x = moved.x; state.z = moved.z;
  state.y = Math.max(0, moved.y - terrainHeight(moved.x, moved.z));
  state.distance += Math.hypot(moved.x - start.x, moved.z - start.z);
  state.peak = Math.max(state.peak, state.y);
  if (state.phase === 6) {
    const gate = gates[state.gate];
    if (gate && segmentDistance([gate[0], terrainHeight(gate[0], gate[1]) + gate[2], gate[1]],
        [start.x, start.y, start.z], [moved.x, moved.y, moved.z]) < 12) {
      const index = state.gate++; state.score += 100; events.push({type: 'gate', index});
    }
  }
  if (contact || landingComplete) {
    const controlled = landingComplete && Math.hypot(state.x, state.z + 54) < .5;
    events.push(finish(state, controlled ? 'landed' : 'terrain-contact'));
  }
  return events;
}
