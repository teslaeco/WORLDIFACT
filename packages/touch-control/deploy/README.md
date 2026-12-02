# Isolated Touch Control publication

This package builds a dedicated static Cloudflare Worker for
`https://worldifact.com/tools/touch-control/`. It does not update the main
WORLDIFACT application, existing mouse assets, the Unreal gallery, or any
authentication session. Deployment is a separate operator step after review.

Both root spellings redirect to `/tools/touch-control/demo/`. The public
package retains `demo/`, `extension/` and the ZIP at the package root, so the
demo's relative script, style and download URLs resolve without rewriting.

The Worker serves only the explicitly selected package files. It has no R2,
service, secret, Durable Object, GPU, input receiver, or account bindings. Its
handler performs no outgoing requests. Same-origin images in the page can use
the existing Creator Mouse poster without changing that original asset.

## Build and verification

Create a reviewed JSON array of public filenames, relative to the assembled
site directory, then run:

```sh
python3 build_worker.py --site ../dist --allowlist public-files.json --output build
python3 -m unittest -v test_build_worker.py
node --test test_worker.mjs
node --check build/worker.mjs
```

The 2 MiB per-file and 5 MiB total budgets apply to this small UI package only,
not WORLDIFACT geometry or texture masters. Source files are copied verbatim;
no minification, image transformation, or remote script fetch occurs. Build
receipts hash every selected file and the final module. Symlinks, duplicate or
noncanonical paths, missing assets and unsupported file types are refused.

The Node tests use synthetic Request/Response objects and an actual temporary
localhost HTTP server. They do not prove browser rendering, extension
installation, accessibility-device behavior, trusted input, or control of a
different browser session. DOM/editor verification belongs to the reviewed UI
package tests. Browser interaction is currently blocked while the owner logs in.

## Operator deployment

Prepared target: Worker `worldifact-touch-control-20261202`, routes
`worldifact.com/tools/touch-control` and
`worldifact.com/tools/touch-control/*`. The same two optional `www` routes can
be assigned to the same Worker. The read-only route inventory on 2026-12-02
showed no overlapping route for this prefix. Recheck immediately before a
write; do not overwrite any existing route that has appeared since then.

Official Cloudflare API operations inspected for this preparation:

1. `GET /accounts/{account_id}/workers/scripts/{script_name}` and
   `GET /zones/{zone_id}/workers/routes` to confirm target absence and scope.
2. `PUT /accounts/{account_id}/workers/scripts/{script_name}` as multipart
   modules: metadata `main_module: worker.mjs`, pinned `compatibility_date`,
   empty `bindings`, and one `application/javascript+module` part containing
   the generated Worker. Never reuse settings or bindings from another Worker.
3. `POST /zones/{zone_id}/workers/routes` for each exact new pattern with
   `script: worldifact-touch-control-20261202`.
4. Read back deployed script/settings and route ownership; perform GET/HEAD
   checks for HTML, all JS/CSS, the extension ZIP, MIME/CSP and a deliberate
   unknown path. Compare downloaded bytes to the build receipt. Publication
   does not establish extension installation or cross-session control.

The extension ZIP is an optional manual install package for a supported browser
owned by the user. It cannot install itself into ChatGPT's cloud browser or
control that other session. A same-document demo is labeled accordingly.

Rollback removes only the newly created route IDs and, if desired, the newly
created Worker. Never modify the Creator Mouse, RunIcon or Unreal routes.
