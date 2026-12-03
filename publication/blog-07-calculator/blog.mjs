import article from './index.html';
import card from './card.html';
import calculator from './kalkulator.html';
import rivers from './rzeki.html';
import bibliography from './publikacja.bib';

const root = '/blog/co-dzieli-kalkulator/';
const pages = new Map([
  [root, [article, null]],
  [root + 'kalkulator.html', [calculator, '9YO3L2s/OCfSXqSdFEOGlygPXBkTeBE0wlqH0ji4KAc=']],
  [root + 'rzeki.html', [rivers, 'nQtFDl0h5dhHfXDUCmtN28nL7fHYRHCoeB9fYcT6pkE=']],
]);

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!['GET', 'HEAD'].includes(request.method)) {
      return new Response(null, {status: 405, headers: {Allow: 'GET, HEAD'}});
    }
    if (url.pathname === root.slice(0, -1) || url.pathname === '/blog') {
      url.pathname += '/';
      return Response.redirect(url, 308);
    }
    if (url.pathname === '/blog/') {
      const archive = await env.ARCHIVE.fetch(request);
      if (!archive.ok || request.method === 'HEAD') return archive;
      const response = new Response(archive.body, archive);
      for (const header of ['ETag', 'Last-Modified', 'Content-Length']) response.headers.delete(header);
      let inserted = false;
      return new HTMLRewriter().on('article.feature', {
        element(element) {
          if (!inserted) {
            element.before(card, {html: true});
            inserted = true;
          }
        }
      }).transform(response);
    }
    if (url.pathname === root + 'publikacja.bib') {
      return new Response(request.method === 'HEAD' ? null : bibliography, {headers: {
        'Content-Type': 'text/plain; charset=utf-8',
        'Content-Disposition': 'attachment; filename="worldifact-blog-07.bib"',
        'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'public, max-age=90'
      }});
    }
    const entry = pages.get(url.pathname);
    if (!entry) return new Response(null, {status: 404});
    const [body, scriptHash] = entry;
    const scriptSources = scriptHash ? "'sha256-" + scriptHash + "'" : "'none'";
    const policy = "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; script-src " +
      scriptSources + "; form-action 'none'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'";
    return new Response(request.method === 'HEAD' ? null : body, {
      headers: {
        'Content-Type': 'text/html; charset=utf-8', 'Content-Language': 'pl',
        'Content-Security-Policy': policy, 'Cache-Control': 'public, max-age=90',
        'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'strict-origin-when-cross-origin',
      }
    });
  }
};
