// Generated asset map contains only the reviewed standalone package.
const ASSETS = __TOUCH_CONTROL_ASSETS__;
export const PREFIX = '/tools/touch-control/';
const HOSTS = new Set(['worldifact.com', 'www.worldifact.com']);
const POLICY = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'none'; font-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";

export default {
  async fetch(request) {
    const url = new URL(request.url);
    const security = {
      'Content-Security-Policy': POLICY,
      'X-Content-Type-Options': 'nosniff',
      'Referrer-Policy': 'no-referrer',
      'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=(), usb=(), bluetooth=()',
      'Cache-Control': 'no-store',
    };
    if (!HOSTS.has(url.hostname)) return new Response('Not found', {status: 404, headers: security});
    if (!['GET', 'HEAD'].includes(request.method)) return new Response(null, {status: 405, headers: {...security, Allow: 'GET, HEAD'}});
    if ([PREFIX.slice(0, -1), PREFIX].includes(url.pathname)) return new Response(null, {status: 302, headers: {...security, Location: PREFIX + 'demo/'}});
    let name = url.pathname.startsWith(PREFIX) ? url.pathname.slice(PREFIX.length) : null;
    if (name === 'demo/') name = 'demo/index.html';
    const file = name !== null && Object.hasOwn(ASSETS, name) ? ASSETS[name] : null;
    if (!file) return new Response(request.method === 'HEAD' ? null : 'Not found', {status: 404, headers: security});
    const headers = {...security, 'Content-Type': file.mime, 'Content-Length': String(file.size), ETag: '"' + file.sha256 + '"'};
    if (file.download) headers['Content-Disposition'] = 'attachment; filename="' + file.download + '"';
    if (request.headers.get('If-None-Match') === headers.ETag) {
      delete headers['Content-Length'];
      return new Response(null, {status: 304, headers});
    }
    if (request.method === 'HEAD') return new Response(null, {headers});
    const body = Uint8Array.from(atob(file.base64), char => char.charCodeAt(0));
    return new Response(body, {headers});
  },
};
