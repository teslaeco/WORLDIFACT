# WORLDIFACT Studio pilot server

This is the reconstructed server source for review. The pilot entry point, request guard and sample generator come from the checked source fixture in the owner package. The MCP wrapper includes the supplied annotation correction and a description in the account-linking challenge. The account adapter, sign-in page and OAuth broker are reconstructed modules. The historical server archive and its reference bundle have different digests.

## Build and test

Run these commands from this directory on Linux with Node 24, npm, Python 3.11 or later and Chrome. The clean-browser test uses the installed `/usr/bin/google-chrome`; set `STUDIO_TEST_CHROME` to the executable path if needed.

```sh
npm ci --no-audit --no-fund
npm test
npm run source:zip
sha256sum dist/studio.mjs dist/WORLDIFACT-Studio-pilot-source.zip
```

`npm run build` bundles the full worker with esbuild and the locked Cloudflare OAuth provider. `npm test` rebuilds it first. The integration tests send HTTP over an ephemeral IPv4 loopback listener to the compiled worker. The private storage binding sends HTTP over a Unix socket to a separate SQLite process. These tests require a host that allows both kinds of socket. Two generated test identities and a local CIMD response replace external services. The route renderer in `review-ingress.mjs` only prints a candidate for review; it does not deploy it. No publisher session or external accounts are required. The source ZIP contains the selected source, lockfile, tests and build instructions. Extracting it into a fresh directory supports the same commands.

The ChatGPT upload is the separately built `WORLDIFACT-Studio-DO-PANELU.zip`. Its one MCP entry connects to the configured HTTPS server. The server source ZIP and `dist/studio.mjs` are maintainer artifacts.

## Runtime configuration

The outer handler is `pilot.mjs`. Its `PRIVATE_STORE` binding reaches the pilot's private storage service, which supplies the OAuth and download-record KV operations, atomic claims and request limits. The SQLite implementation in `private-store.mjs` persists claims and honors KV expirations, including the requested one-hour download TTL. The integration suite uses the same implementation with temporary data. Configure the worker runtime with `global_fetch_strictly_public` when fetching public CIMD documents.

| Binding | Use |
| --- | --- |
| `MCP_RESOURCE_URL` | Exact public HTTPS resource URL ending in `/mcp` |
| `MCP_OAUTH_CLIENT_ID`, `MCP_OAUTH_REDIRECT_URI` | Exact verified CIMD URL and redirect URI supplied by the publisher |
| `PILOT_SUBJECTS` | Two distinct approved pilot subject IDs, supplied at runtime |
| `STUDIO_REVIEW_SUBJECT` | Optional third subject, dedicated solely to sample review. Omit to keep the original two-person cohort. A duplicate or invalid value stops service. |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY` | Existing identity provider origin and publishable client key for sign-in and identity verification |
| `STUDIO_GOOGLE_CALLBACK_URL`, `SUPABASE_GOOGLE_REDIRECT_READY` | Optional Google sign-in using an explicitly confirmed provider callback |
| `PRIVATE_STORE` | Private service binding for `/kv`, `/claim` and `/limit` |

To run the SQLite host separately on Linux, create a directory owned by the process user and set the limits for each one-minute bucket. The values below are examples for a local run.

```sh
mkdir -m 700 /path/to/private-studio-dir
STUDIO_LIMITS_JSON='{"global":120,"peer":120,"download":30,"login":10,"broker":60,"account":30}' \
  node private-store.mjs /path/to/private-studio-dir
```

The host opens the Unix socket `studio-store.sock` and stores its private database in `studio.sqlite` in that directory. Point the worker's private service binding to this socket. Keep the directory outside the checkout.

Studio supports `studio:samples`. The reconstructed wrapper exposes tool discovery to the MCP client and challenges anonymous tool calls. The service stores a new owner-bound handle for each successful sample call. The generator's inherited MCP `initialize` response reports its own version, `0.1.0`. Use the compiled bundle digest to identify this reconstruction. Live-edge access behavior, the publisher's CIMD pair, account isolation and a real ChatGPT sign-in and file download require independent verification.
