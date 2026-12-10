// Service binding for the standalone pilot. The command-line host listens only on a Unix socket.
import {DatabaseSync} from 'node:sqlite'
import {createServer} from 'node:http'
import {lstatSync} from 'node:fs'
import {join} from 'node:path'

const groups = ['global', 'peer', 'download', 'login', 'account', 'broker']
const maxBody = 1024 * 1024

function valid(condition) {
  if (!condition) throw new TypeError('Invalid storage request')
}

export function openStore(filename, limits, clock = Date.now) {
  valid(groups.every(group => Number.isSafeInteger(limits[group]) && limits[group] > 0))
  const db = new DatabaseSync(filename)
  db.exec(`
    PRAGMA busy_timeout=5000;
    PRAGMA secure_delete=ON;
    CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL, metadata TEXT, expires INTEGER);
    CREATE INDEX IF NOT EXISTS kv_expiry ON kv(expires);
    CREATE TABLE IF NOT EXISTS claims (digest TEXT PRIMARY KEY, expires INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS claim_expiry ON claims(expires);
    CREATE TABLE IF NOT EXISTS limits (bucket TEXT, subject TEXT, minute INTEGER, count INTEGER NOT NULL,
      PRIMARY KEY (bucket, subject, minute));
  `)
  const put = db.prepare('INSERT OR REPLACE INTO kv VALUES (?, ?, ?, ?)')
  const get = db.prepare('SELECT value FROM kv WHERE key=? AND (expires IS NULL OR expires>?)')
  const remove = db.prepare('DELETE FROM kv WHERE key=?')
  const page = db.prepare(`SELECT key, metadata, expires FROM kv WHERE key > ?
    AND substr(key,1,length(?)) = ? AND (expires IS NULL OR expires>?) ORDER BY key LIMIT ?`)
  const claim = db.prepare(`INSERT INTO claims VALUES (?, ?) ON CONFLICT(digest)
    DO UPDATE SET expires=excluded.expires WHERE claims.expires<=?`)
  const increment = db.prepare(`INSERT INTO limits VALUES (?, ?, ?, 1)
    ON CONFLICT(bucket,subject,minute) DO UPDATE SET count=count+1 WHERE count < ?`)
  const cleanup = [db.prepare('DELETE FROM kv WHERE expires<=?'), db.prepare('DELETE FROM claims WHERE expires<=?'),
    db.prepare('DELETE FROM limits WHERE minute<?')]
  let lastCleanup = -1

  function kv(op, args, now) {
    valid(Array.isArray(args))
    if (op === 'list') {
      const {prefix = '', cursor = '', limit = 1000} = args[0] ?? {}
      valid(typeof prefix === 'string' && typeof cursor === 'string' &&
        Number.isSafeInteger(limit) && limit >= 1 && limit <= 1000)
      const after = Buffer.from(cursor, 'base64url').toString('utf8')
      const rows = page.all(after, prefix, prefix, now, limit + 1)
      const complete = rows.length <= limit
      const keys = rows.slice(0, limit).map(row => {
        const record = {name: row.key}
        if (row.metadata !== null) record.metadata = JSON.parse(row.metadata)
        if (row.expires !== null) record.expiration = row.expires
        return record
      })
      return complete ? {keys, list_complete: true}
        : {keys, list_complete: false, cursor: Buffer.from(keys.at(-1).name).toString('base64url')}
    }
    const [key, value, options = {}] = args
    valid(typeof key === 'string' && key.length > 0 && Buffer.byteLength(key) <= 512)
    if (op === 'get') {
      const format = typeof value === 'string' ? value : value?.type ?? 'text'
      valid(format === 'text' || format === 'json')
      const row = get.get(key, now)
      return row && format === 'json' ? JSON.parse(row.value) : row?.value ?? null
    }
    if (op === 'delete') {
      remove.run(key)
      return null
    }
    valid(op === 'put' && typeof value === 'string' && options && typeof options === 'object')
    let expires = options.expiration ?? null
    if (options.expirationTtl !== undefined) {
      valid(expires === null && Number.isSafeInteger(options.expirationTtl) && options.expirationTtl > 0)
      expires = now + options.expirationTtl
    }
    valid(expires === null || (Number.isSafeInteger(expires) && expires > now))
    put.run(key, value, JSON.stringify(options.metadata) ?? null, expires)
    return null
  }

  return {
    close: () => db.close(),
    async fetch(request) {
      const path = new URL(request.url).pathname
      if (request.method !== 'POST') return new Response(null, {status: 405})
      if (!['/kv', '/claim', '/limit'].includes(path)) return new Response(null, {status: 404})
      try {
        const raw = await request.text()
        if (Buffer.byteLength(raw) > maxBody) return new Response(null, {status: 413})
        const body = JSON.parse(raw)
        const now = Math.floor(clock() / 1000), minute = Math.floor(now / 60)
        if (lastCleanup !== minute) {
          cleanup[0].run(now)
          cleanup[1].run(now)
          cleanup[2].run(minute)
          lastCleanup = minute
        }
        if (path === '/kv') return Response.json(kv(body.op, body.args, now))
        if (path === '/claim') {
          valid(typeof body === 'string' && /^[a-f0-9]{64}$/.test(body))
          // Outlive the provider's ten-minute authorization code and consent lifetimes.
          const inserted = claim.run(body, now + 900, now).changes > 0
          return new Response(null, {status: inserted ? 204 : 409})
        }
        valid(groups.includes(body.group) && typeof body.subject === 'string' &&
          body.subject.length > 0 && body.subject.length <= 2048)
        const allowed = increment.run(body.group, body.subject, minute, limits[body.group]).changes > 0
        return new Response(null, {status: allowed ? 204 : 429})
      } catch (error) {
        return new Response(null, {status: error instanceof SyntaxError || error instanceof TypeError ? 400 : 503})
      }
    },
  }
}

if (import.meta.main) {
  const dir = process.argv[2]
  if (!dir || !process.env.STUDIO_LIMITS_JSON) throw Error('Provide a private directory and STUDIO_LIMITS_JSON')
  const stat = lstatSync(dir)
  if (!stat.isDirectory() || stat.uid !== process.getuid() || (stat.mode & 0o077)) {
    throw Error('The store directory must be owned by this user and have mode 0700')
  }
  process.umask(0o077)
  const store = openStore(join(dir, 'studio.sqlite'), JSON.parse(process.env.STUDIO_LIMITS_JSON))
  const host = createServer(async (req, res) => {
    try {
      let size = 0
      const chunks = []
      for await (const chunk of req) {
        size += chunk.length
        if (size > maxBody) { res.writeHead(413).end(); return }
        chunks.push(chunk)
      }
      if (req.method !== 'POST') { res.writeHead(405).end(); return }
      const request = new Request(new URL(req.url, 'http://store'), {method: 'POST', body: Buffer.concat(chunks)})
      const reply = await store.fetch(request)
      res.writeHead(reply.status, {'Cache-Control': 'no-store', 'Content-Type': 'application/json'})
      res.end(Buffer.from(await reply.arrayBuffer()))
    } catch { res.writeHead(503).end() }
  })
  host.listen(join(dir, 'studio-store.sock'))
  const stop = () => host.close(() => store.close())
  process.once('SIGINT', stop)
  process.once('SIGTERM', stop)
}
