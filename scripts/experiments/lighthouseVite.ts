import { execFile } from 'node:child_process'
import { resolve } from 'node:path'
import { promisify } from 'node:util'
import type { Plugin } from 'vite'

const execute = promisify(execFile)
const prefix = '/experiments/lighthouse/_local-shape/'
const loopback = new Set(['localhost', '127.0.0.1', '[::1]'])

export function lighthouseCpuQueue(): Plugin {
  return {
    name: 'lighthouse-local-cpu-queue',
    apply: 'serve',
    configureServer(server) {
      const python = process.env.STUDIO_SHAPE_PYTHON
      const workspace = process.env.WF_SHAPE_WORKSPACE
      const script = resolve(server.config.root, 'scripts/experiments/shape_study.py')
      server.middlewares.use(async (req, res, next) => {
        if (!req.url?.startsWith(prefix)) return next()
        res.setHeader('content-type', 'application/json; charset=utf-8')
        res.setHeader('cache-control', 'no-store')
        const end = (status: number, body: unknown) => {
          res.statusCode = status
          res.end(JSON.stringify(body))
        }
        let host: URL
        try { host = new URL('http://' + req.headers.host) } catch { return end(400, {error: 'invalid-host'}) }
        if (!python || !workspace || !loopback.has(host.hostname)) return end(503, {enabled: false})
        const route = req.url.slice(prefix.length)
        const args: string[] = []
        if (req.method === 'GET' && route === 'status') args.push('status')
        else if (req.method === 'POST' && (route === 'text' || route === 'image')) {
          let origin: URL | undefined
          try { origin = new URL(String(req.headers.origin)) } catch { /* Missing or invalid browser origin. */ }
          if (origin?.host !== host.host || !['https:', 'http:'].includes(origin.protocol) ||
              req.headers['x-worldifact-study'] !== 'lighthouse' || req.headers['sec-fetch-site'] === 'cross-site')
            return end(403, {error: 'same-origin-required'})
          if (req.headers['transfer-encoding'] || Number(req.headers['content-length'] || 0) !== 0)
            return end(400, {error: 'fixed-input-only'})
          args.push('submit', route)
          const retry = req.headers['if-match']
          if (typeof retry === 'string' && /^shap-e-(text|image)-[0-9a-f]{32}$/.test(retry)) args.push('--id', retry)
        } else return end(404, {error: 'not-found'})
        try {
          const {stdout} = await execute(python, [script, ...args], {timeout: 10000, maxBuffer: 32768})
          end(req.method === 'POST' ? 202 : 200, JSON.parse(stdout))
        } catch { end(503, {error: 'local-worker-unavailable'}) }
      })
    },
  }
}
