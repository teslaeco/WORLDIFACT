import {isAbsolute, normalize} from 'node:path'

// Offline rendering only. Supply the verified full-service Unix socket when
// preparing a future change. This module never reads bindings or calls an API.
const uuid = '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
const paths = [
  '[.]well-known/(oauth-authorization-server|oauth-protected-resource(/mcp)?)',
  'mcp', 'oauth/(authorize|token)', 'login', 'studio-login[.]js',
  'api/account/(config|login|logout)', 'api/mcp/connection', 'download/' + uuid,
]

export function pilotIngressRule(socket) {
  if (!socket || !isAbsolute(socket) || normalize(socket) !== socket ||
      !/^\/[A-Za-z0-9_./-]+[.]sock$/.test(socket) || /\/(discovery|listing|studio-store)[.]sock$/.test(socket)) {
    throw new Error('Provide the absolute path to the separate full-service socket')
  }
  return {hostname: 'studio-pilot.worldifact.com', path: '^/(' + paths.join('|') + ')$', service: 'unix:' + socket}
}

if (import.meta.main) console.log(JSON.stringify(pilotIngressRule(process.argv[2]), null, 2))
