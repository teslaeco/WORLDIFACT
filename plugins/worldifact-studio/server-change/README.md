# Studio server annotations

The public MCP wrapper stores a fresh, owner-bound handle for each successful sample call. The patch changes its `tools/list` response to declare `readOnlyHint: false` and `idempotentHint: false`. Apply it to the separate Studio server source with `git apply /path/to/studio-tool-annotations.patch`. The plugin ZIP contains client-side configuration and icons only.

Run the following from the repository root on Linux with Node 24, Python 3.11+, Git, esbuild 0.28.1 and workerd 1.20260911.1. The GitHub root lockfile installs both binaries with `npm ci`. Supply the checked source fixture from the private owner package as an external file.

```sh
python3 plugins/worldifact-studio/server-change/check.py /path/to/zmiana-serwera/fixture-zrodel.zip
```

In a checkout without a root npm project, install the pinned tools outside the checkout and pass their binary directory to either test command.

```sh
tool_dir=$(mktemp -d)
npm install --prefix "$tool_dir" --no-save --package-lock=false esbuild@0.28.1 workerd@1.20260911.1
python3 plugins/worldifact-studio/server-change/check.py /path/to/zmiana-serwera/fixture-zrodel.zip \
  --bin-dir "$tool_dir/node_modules/.bin"
```

The test patches a temporary copy of the Studio pilot, wrapper, guard and generator. It exercises each of the four tools twice through the MCP handler, checks eight distinct stored handles and their requested one-hour TTL, and checks file access with two synthetic identities. It runs the suite on the source and on the compiled worker. A local workerd smoke test also checks the compiled tool declarations and anonymous challenge. The fixture supplies test doubles for identity, account routes, login and storage.

For a full release build, supply the original private Studio server ZIP and the pinned npm tarball for `@cloudflare/workers-oauth-provider@1.2.1` (obtainable with `npm pack --ignore-scripts --pack-destination /tmp @cloudflare/workers-oauth-provider@1.2.1`).

```sh
python3 plugins/worldifact-studio/server-change/check.py /path/to/Studio-RFC9207-discovery-SZKIC.zip \
  --provider-tarball /tmp/cloudflare-workers-oauth-provider-1.2.1.tgz
```

This mode checks both inputs by digest, builds the full worker with the original broker and checks its SHA-256 against the reference rebuild. It runs workerd against that bundle before substituting the test broker for the synthetic-account tests. All checks use local storage doubles. Real ChatGPT OAuth, production storage expiry and access with real accounts require separate evidence.
