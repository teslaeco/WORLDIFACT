# Review and release the Studio guest pages

The publisher’s December 10 screenshot shows the existing 0.2.1 draft. The proposed website, privacy and terms URLs are pending. This branch leaves those fields absent. The existing support URL is https://github.com/teslaeco/WORLDIFACT/issues. The four static HTML documents are drafts for the owner. They do not activate a route or change the plugin ZIP.

## Preview the exact site bundle

Run from the repository root with Python 3. Use a fresh temporary directory.

```sh
site_tmp=$(mktemp -d)
python3 plugins/worldifact-studio/build_site.py "$site_tmp/studio-site.zip"
python3 -m zipfile -e "$site_tmp/studio-site.zip" "$site_tmp/site"
python3 -m http.server 8741 --bind 127.0.0.1 --directory "$site_tmp/site"
```

Open the product page at the root of that local server. Follow the links to support, privacy and terms in both languages. The separated assets directory contains the original 256 px RunIcon and its static first frame. Switch the browser to reduced motion to see the static image. The HTML, two icons and their relative paths comprise the complete site bundle.

## Facts that require publisher approval

Confirm the registered legal identity against the publisher selection and the identity shown on the eventual product page. Confirm the deployed providers, retention and deletion behavior for grants, download handles, logs and backups, and the applicable legal basis, locations, transfers, user rights, contact and effective date. The server requests a 3,600 second download record lifetime; a test of that value does not establish other retention periods. Confirm how an ordinary approved user and an independent reviewer obtain access.

Once the owner approves final copy, replace draft notices and remaining instructions to the owner with the approved text in both languages. Record the approval outside public source when it contains personal information. Deployment requires a separate authorized action. Use only the verified dedicated Studio host and the static page paths; preserve the OAuth, MCP and download routing.

## Check the deployed response as a guest

```sh
python3 -B -m unittest discover -s plugins/worldifact-studio/review -p test_check_public_pages.py -v
python3 -B plugins/worldifact-studio/review/check_public_pages.py
```

| Portal field | Candidate or saved URL | December 10 guest result |
| --- | --- | --- |
| websiteURL | https://studio-pilot.worldifact.com/ | 404; leave unset |
| privacyPolicyURL | https://studio-pilot.worldifact.com/privacy | 404; leave unset |
| termsOfServiceURL | https://studio-pilot.worldifact.com/terms | 404; leave unset |
| supportURL | https://github.com/teslaeco/WORLDIFACT/issues | 200, public issue tracker; already supplied |

The guest check validates page identity and selected visible content. Also read the complete live pages to confirm their coverage and publisher identity. Use separate ordinary-browser guest and portal scan checks. When verified, set only the approved URL fields in the portable manifest and compatibility overlay, keeping existing review metadata, release notes, translation, CIMD and icons. Reconcile the ZIP checksum and associated regression test when intentionally changing a portal upload. Inspect the existing saved draft before any replacement. Submission comes after the confirmed live OAuth flow, reviewer access, recording, required scans and personal declarations.
