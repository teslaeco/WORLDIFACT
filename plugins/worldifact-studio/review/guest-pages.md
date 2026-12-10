# Review and release the Studio guest pages

The existing 0.2.1 publisher draft is unpublished. The dedicated Studio host now serves the product and support pages without login. Privacy and terms are still owner drafts. The portal website field can be filled individually; the current portal ZIP and saved GitHub support field stay in place.

## Preview the exact site bundle

Run from the repository root with Python 3. Use a fresh temporary directory.

```sh
site_tmp=$(mktemp -d)
python3 plugins/worldifact-studio/build_site.py "$site_tmp/studio-site.zip"
python3 -m zipfile -e "$site_tmp/studio-site.zip" "$site_tmp/site"
python3 -m http.server 8741 --bind 127.0.0.1 --directory "$site_tmp/site"
```

Open the product page at the root of that local server. Follow the support link. For private review, visit the bilingual drafts at /privacy/ and /terms/ on the local preview. Only the product, support and two icons are served on the pilot host. The separated assets directory contains the original 256 px RunIcon and its static first frame. Switch the browser to reduced motion to see the static image. The HTML, two icons and their relative paths comprise the complete site bundle.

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
| websiteURL | https://studio-pilot.worldifact.com/ | 200; verified for the website field |
| privacyPolicyURL | https://studio-pilot.worldifact.com/privacy | 404; leave unset |
| termsOfServiceURL | https://studio-pilot.worldifact.com/terms | 404; leave unset |
| supportURL | https://github.com/teslaeco/WORLDIFACT/issues | 200, public issue tracker; already supplied |

The dedicated support page at https://studio-pilot.worldifact.com/support also returned 200. The original APNG and static cover matched their package digests. Anonymous /health and both discovery documents returned 200. Anonymous /mcp returned 401 with the dedicated resource metadata URL and studio:samples. The installed discovery responder does not implement account linking or protected downloads. Eight reviewer cases still await a run in ChatGPT with an authorized independent reviewer account. Capture consent, export, cross-account denial and revocation using separate sessions, keeping all credentials and file handles out of the recording.

To roll back just the public pages, read and compare the dedicated tunnel configuration with the post-change version, remove only the exact static rule, preserve discovery, health and catch-all, and recheck those endpoints before disabling the listing user service. The pre-change snapshot is held on the pilot host.

The guest check validates page identity and selected visible content. Also read the complete live pages to confirm their coverage and publisher identity. Use separate ordinary-browser guest and portal scan checks. When verified, set only the approved URL fields in the portable manifest and compatibility overlay, keeping existing review metadata, release notes, translation, CIMD and icons. Reconcile the ZIP checksum and associated regression test when intentionally changing a portal upload. Inspect the existing saved draft before any replacement. Submission comes after the confirmed live OAuth flow, reviewer access, recording, required scans and personal declarations.
