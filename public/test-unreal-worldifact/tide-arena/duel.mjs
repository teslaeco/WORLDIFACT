// Airborne sparring on a fixed XY plane. Distances are metres and time is seconds.
export const floorHeight = 0.03;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const profile = () => ({ shield: 100, charge: 60, x: 0, y: floorHeight, vx: 0, vy: 0,
  facing: 1, pose: 'ready', time: 0, recharge: 0, guard: false, step: 0, lastTouch: -5,
  dash: 0, phase: 0, hits: 0, pulses: 0, previous: {} });

export function match() {
  const left = profile(), right = profile();
  left.x = -2.8; right.x = 2.8; right.facing = -1;
  return { fighters: [left, right], shots: [], sparks: [], clock: 0, remaining: 90,
    winner: null, aiClock: 0, aiAction: {}, rounds: 1 };
}

function effect(state, x, y, owner, shielded) {
  state.sparks.push({ x, y, owner, age: 0, shielded });
}

function connect(state, source, target, damage, owner) {
  if (target.dash > 0) return;
  const guarded = target.guard && target.charge >= 6;
  target.shield = Math.max(0, target.shield - (guarded ? 1 : damage));
  if (guarded) target.charge -= 6;
  else {
    target.vx += source.facing * (2.4 + damage * 0.19);
    target.pose = 'recoil'; target.time = 0.24;
    source.hits++;
  }
  effect(state, target.x, target.y + 1.15, owner, guarded);
}

function fighterStep(state, index, input, dt) {
  const actor = state.fighters[index], opponent = state.fighters[1-index];
  const down = key => Boolean(input[key]) && !actor.previous[key];
  actor.facing = opponent.x >= actor.x ? 1 : -1;
  actor.time = Math.max(0, actor.time - dt);
  actor.dash = Math.max(0, actor.dash - dt);
  actor.recharge = Math.max(0, actor.recharge - dt);
  actor.guard = Boolean(input.guard) && actor.time === 0 && actor.charge > 0;
  actor.charge = clamp(actor.charge + (actor.guard ? -2 : 11)*dt, 0, 100);
  const move = clamp(input.move || 0, -1, 1), lift = clamp(input.lift || 0, -1, 1);
  if (!actor.time && !actor.guard) {
    if (down('dash') && actor.charge >= 12 && !actor.recharge) {
      actor.charge -= 12; actor.dash = 0.19; actor.time = 0.22; actor.recharge = 0.46;
      actor.vx = (move ? Math.sign(move) : actor.facing) * 17; actor.pose = 'dash';
    } else if (down('touch')) {
      actor.step = state.clock-actor.lastTouch < 0.76 ? (actor.step+1)%3 : 0;
      actor.lastTouch = state.clock; actor.pose = ['reach','cross','lift'][actor.step]; actor.time = 0.36;
      if (Math.abs(actor.x-opponent.x) < 1.85 && Math.abs(actor.y-opponent.y) < 1.25)
        connect(state, actor, opponent, [8,10,14][actor.step], index);
    } else if (down('pulse') && actor.charge >= 22) {
      actor.charge -= 22; actor.pulses++; actor.pose = 'pulse'; actor.time = 0.42;
      state.shots.push({ x: actor.x + 0.52*actor.facing, y: actor.y+1.22,
        vx: actor.facing*13, vy: 0, owner: index, age: 0 });
    } else actor.pose = Math.abs(lift)>0.05 || actor.y>0.15 ? 'hover' : Math.abs(move)>0.05 ? 'step' : 'ready';
  }
  if (actor.guard) actor.pose = 'guard';
  if (!actor.dash) actor.vx += ((actor.guard?1.0:4.8)*move-actor.vx)*(1-Math.exp(-8*dt));
  actor.vy += (lift*3.6-actor.vy)*(1-Math.exp(-7*dt));
  actor.x = clamp(actor.x+actor.vx*dt,-11.5,11.5);
  actor.y = clamp(actor.y+actor.vy*dt, floorHeight, 5.5);
  actor.phase += dt * (3.2 + Math.abs(actor.vx)*1.4);
  actor.previous = {...input};
}

export function rival(state, dt) {
  state.aiClock -= dt;
  const [human, ai] = state.fighters;
  const gap = Math.abs(human.x-ai.x), vertical = human.y-ai.y;
  const approaching = state.shots.some(s=>s.owner===0 && Math.abs(s.x-ai.x)<3.3 && Math.abs(s.y-ai.y-1)<1);
  if (state.aiClock <= 0) {
    state.aiClock = 0.17;
    const beat = Math.floor(state.clock*3.3);
    state.aiAction = { move: gap>1.45 ? Math.sign(human.x-ai.x) : 0,
      lift: Math.abs(vertical)>0.2 ? Math.sign(vertical) : 0,
      guard: approaching || (gap<2.1 && beat%7===0), touch: gap<1.83 && beat%2===0,
      pulse: gap>3 && beat%8===2, dash: gap>6 && beat%13===1 };
  }
  return state.aiAction;
}

export function tick(state, human, ai, dt) {
  if (state.winner !== null || !Number.isFinite(dt) || dt<=0) return;
  dt = Math.min(dt, 0.05);
  state.clock += dt; state.remaining = Math.max(0,90-state.clock);
  fighterStep(state, 0,human,dt); fighterStep(state,1,ai,dt);
  const [p,q]=state.fighters;
  if (Math.abs(p.y-q.y)<1.25 && Math.abs(p.x-q.x)<0.68) {
    const correction=(0.68-Math.abs(p.x-q.x))*Math.sign(q.x-p.x || 1)*0.5;
    p.x=clamp(p.x-correction,-11.5,11.5); q.x=clamp(q.x+correction,-11.5,11.5);
  }
  for (const s of state.shots) {
    const old=s.x; s.x+=s.vx*dt; s.y+=s.vy*dt; s.age+=dt;
    const target=state.fighters[1-s.owner];
    if (Math.abs(s.y-target.y-1.15)<0.92 && target.x>=Math.min(old,s.x)-0.35 && target.x<=Math.max(old,s.x)+0.35) {
      connect(state,state.fighters[s.owner],target,13,s.owner); s.age=4;
    }
  }
  state.shots=state.shots.filter(s=>s.age<2.4 && Math.abs(s.x)<13);
  state.sparks.forEach(s=>s.age+=dt); state.sparks=state.sparks.filter(s=>s.age<0.32);
  if (!p.shield || !q.shield || !state.remaining) state.winner=p.shield===q.shield?'draw':p.shield>q.shield?'left':'right';
}
