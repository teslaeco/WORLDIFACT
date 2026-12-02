import { DurableObject, WorkerEntrypoint } from 'cloudflare:workers';

const POD = 'cbg4qqz83e85rw';
const ENDPOINT = 'https://api.runpod.io/v2/pods/' + POD;
const MINUTE = 60_000;
const SESSION = 30 * MINUTE;
const GRACE = 10 * MINUTE;
const MAX_HOURLY = 0.65;
const RESERVE_CENTS = Math.ceil(MAX_HOURLY * (SESSION + GRACE) / (60 * MINUTE) * 100);

function reply(state, startEnabled=false, extra={}) {
  return Response.json({state, startEnabled, ...extra}, {headers:{'Cache-Control':'no-store'}});
}
function allowed(request) {
  const url = new URL(request.url);
  return url.origin === 'https://power.internal' && !url.search &&
    !request.body && (request.method === 'GET' && url.pathname === '/status' ||
    request.method === 'POST' && ['/start','/stop'].includes(url.pathname));
}
function mapped(status) {
  return ({RUNNING:'running', EXITED:'stopped', STARTING:'starting', PROVISIONING:'starting'})[status] ?? 'unavailable';
}
export default { fetch: () => new Response(null, {status:404}) };
export class PortalPower extends WorkerEntrypoint {
  async fetch(request) {
    if (!allowed(request)) return new Response(null,{status:404});
    const id = this.env.LEASE.idFromName(POD);
    return this.env.LEASE.get(id).fetch(request);
  }
}
export class PowerLease extends DurableObject {
  async fetch(request) {
    if (!allowed(request)) return new Response(null,{status:404});
    if (!this.env.RUNPOD_API_KEY) return reply('unavailable');
    return this.ctx.blockConcurrencyWhile(async () => {
      try { return await this.handle(new URL(request.url).pathname); }
      catch { return reply('unavailable'); }
    });
  }
  async provider(action) {
    const headers = {Authorization:'Bearer ' + this.env.RUNPOD_API_KEY};
    const init = {headers, redirect:'manual', signal:AbortSignal.timeout(5000)};
    if (action) {
      headers['Content-Type'] = 'application/json';
      Object.assign(init, {method:'POST', body:JSON.stringify({action})});
    }
    const res = await fetch(ENDPOINT + (action ? '/action' : ''), init);
    if (!res.ok) throw Error('Provider unavailable');
    if (action) return;
    const pod = await res.json();
    if (pod.id !== POD) throw Error('Pod mismatch');
    // Return only the allowlisted fields. The provider response can contain secret environment values.
    return {state:mapped(pod.status), actions:Array.isArray(pod.actions)?pod.actions:[], rate:pod.cost, locked:pod.locked};
  }
  initialBudget() {
    if (!/^\d{1,4}$/.test(this.env.REMAINING_CENTS ?? '')) return 0;
    return Math.min(1000, Number(this.env.REMAINING_CENTS));
  }
  async canRestore() {
    if (!this.env.COLD_RESTORE) return false;
    try {
      const res = await this.env.COLD_RESTORE.fetch('https://restore.internal/capabilities', {signal:AbortSignal.timeout(3000)});
      if (!res.ok) return false;
      const body = await res.json();
      return body.pod === POD && body.ready === true;
    } catch { return false; }
  }
  async handle(path) {
    const store = this.ctx.storage;
    const pod = await this.provider();
    const ledger = await store.get('ledger') ?? {reserved:0};
    if (path === '/stop') {
      if (!ledger.session && pod.state === 'stopped') return reply('stopped');
      if (!ledger.session && !pod.actions.includes('stop')) return reply(pod.state);
      ledger.session ??= {since:Date.now(),deadline:Date.now(),external:true};
      ledger.session.stopping = true;
      await store.transaction(async tx => {
        await tx.put('ledger',ledger);
        await tx.setAlarm(Date.now()+1000);
      });
      return reply('stopping');
    }
    if (ledger.session) {
      if (ledger.session.stopping) return reply('stopping');
      return reply(pod.state === 'stopped' ? 'starting' : pod.state);
    }
    if (pod.state !== 'stopped') return reply(pod.state);
    const available = this.initialBudget() - ledger.reserved;
    const enabled = pod.locked === false && pod.actions.includes('start') && Number.isFinite(pod.rate) &&
      pod.rate > 0 && pod.rate <= MAX_HOURLY && available >= RESERVE_CENTS && await this.canRestore();
    if (!enabled || path === '/status') return reply('stopped', enabled);
    // An ambiguous provider response may already have started a paid pod. Persist the reservation
    // and independent deadline before dispatch. Retrying clients observe the same lease.
    const now = Date.now();
    ledger.reserved += RESERVE_CENTS;
    ledger.session = {since:now,deadline:now+SESSION};
    await store.transaction(async tx => {
      await tx.put('ledger',ledger);
      await tx.setAlarm(now+15_000);
    });
    await this.provider('start');
    return reply('starting');
  }
  async alarm() {
    return this.ctx.blockConcurrencyWhile(async () => {
      const store = this.ctx.storage;
      const ledger = await store.get('ledger');
      if (!ledger?.session) return;
      const session = ledger.session;
      // Always reschedule before remote I/O, including during provider and restore outages.
      await store.setAlarm(Date.now()+15_000);
      const now = Date.now();
      try {
        const pod = await this.provider();
        if (session.stopping || now >= session.deadline) {
          session.stopping = true;
          if (pod.state === 'stopped' && (session.seenRunning || session.external || now >= session.deadline+GRACE)) {
            // Reserve the worst-case interval even for a short session. Charge extra time if an
            // outage delayed shutdown beyond the reserved window; never silently refund spend.
            if (!session.external) ledger.reserved += Math.ceil(MAX_HOURLY * Math.max(0,now-session.deadline-GRACE) / (60*MINUTE)*100);
            delete ledger.session;
            await store.transaction(async tx => { await tx.put('ledger',ledger); await tx.deleteAlarm(); });
            return;
          }
          await store.put('ledger',ledger);
          if (pod.actions.includes('stop')) await this.provider('stop');
          return;
        }
        if (pod.state !== 'running') return;
        session.seenRunning = true;
        await store.put('ledger',ledger);
        if (session.restored) return;
        // The Oracle restore service accepts an idempotency key and derives the fixed target itself.
        const r = await this.env.COLD_RESTORE.fetch('https://restore.internal/restore',{
          method:'POST',headers:{'Idempotency-Key':'lease-'+session.since},signal:AbortSignal.timeout(5000)
        });
        if (r.ok && (await r.json()).ready === true) {
          session.restored = true;
          await store.put('ledger',ledger);
        }
      } catch { /* The scheduled alarm retries and the fixed deadline remains in storage. */ }
    });
  }
}
