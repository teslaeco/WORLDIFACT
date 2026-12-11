# WORLDIFACT Studio

[Download the 0.2.1 working ZIP](./WORLDIFACT-Studio-DO-PANELU.zip) for local inspection. The mobile error was reported for the outer owner package, where the plugin manifests sit inside another ZIP. The publisher’s December 10 screenshot shows an existing unpublished 0.2.1 draft with incomplete MCP setup and missing website, privacy, terms and review information. The screenshot does not identify the uploaded ZIP digest or show a successful portal scan.

## Build and verify

Run from the repository root with Python 3. The builder writes the ZIP next to this README. In the GitHub project, `npm run studio:zip` invokes the same builder and `npm test` includes the ZIP regressions. It packs five named files from `package/`, including the hidden manifest.

```sh
python3 plugins/worldifact-studio/archive.py build
python3 plugins/worldifact-studio/test_archive.py
python3 plugins/worldifact-studio/archive.py check /path/to/downloads/WORLDIFACT-Studio-DO-PANELU.zip
```

The 0.2.1 working ZIP is 15,189 bytes. Its SHA-256 is `145c5154cedf25bd0bb61e35cc06529cbd2d9ccdb118cc9311b7de1f56416de2`. Compared with the previous ZIP, only the two manifests changed. Both now set `websiteURL` to https://studio-pilot.worldifact.com/. This artifact has not been uploaded to OpenAI. The two manifests have matching English and Polish listing metadata. The single streamable HTTP MCP uses `https://studio-pilot.worldifact.com/mcp`, OAuth CIMD and the `studio:samples` scope. The public contact is support@worldifact.com.

## Evidence for review

| Check | Command or observation | Result |
| --- | --- | --- |
| Download format | `archive.py check` on both supplied archive types | Standalone ZIP passes. The outer package fails and the message names the standalone ZIP to select. |
| Schemas, listing and images | `python3 kontrola/testy_lokalne.py` from the external owner package | Portable plugin schema, base MCP schema and OpenAI-specific auth checks passed. The generic MCP schema alone rejects the per-server OpenAI extension. Both listings describe access by approved pilot accounts. The static cover matches frame one pixel for pixel. |
| Original RunIcon | Same command | 256 × 256, 12 frames, 2.4 s, 9,718 bytes. SHA-256 `4bd46e50ad3e448f0386021bd9201518fd77f9f9a3ba88a911bce6f0afe9481c`. |
| Five offline outputs | Same command | Generated and compared the tower GLB, seeded island GLB, five-checkpoint HTML game, 12-frame sample icon and 10 mm cube GLB. The game reached the finish and restarted. All five matched the supplied reference bytes. |
| Download handles | `python3 zmiana-serwera/check.py` in the external package and [the source and bundle check](./server-change/README.md) | The original wrapper passed 3/4 tests. The patched source passed 4/4. The compiled worker passed 4/4 and the workerd smoke test passed 1/1 with test identity and storage. Eight successful calls produced eight distinct handles. A synthetic owner fetched its GLB and another subject received 403. This check covers the supplied wrapper and fixture. The reconstructed pilot is tested separately. |
| Public endpoint | `python3 kontrola/publiczne_https.py` from the external package | The readiness client received 200 from health and both discovery documents. An anonymous MCP POST returned 401 with the protected resource metadata URL and scope. The default Python client encountered Cloudflare 403 (1010). |
| Guest information | Anonymous GETs on the Studio host | The dedicated product page and GitHub Issues support URL returned 200 in the website-field check. The last guest check of privacy and terms returned 404. |

The bilingual [product](./site/index.html), [privacy](./site/privacy/index.html), [terms](./site/terms/index.html) and [support](./site/support/index.html) pages are maintained on this branch. Privacy and terms are review drafts. [Prepare and verify the guest site](./review/guest-pages.md) describes the static site ZIP, the original icons and the approval and live checks. [Review walkthrough](./review/walkthrough.md) covers the eight prompts and the evidence required from ChatGPT. The portal ZIP excludes these drafts.

## Reconstructed pilot

The [standalone pilot](./pilot/README.md) contains the supplied generator and wrapper plus reconstructed account and OAuth modules. Run `npm ci`, `npm test` and `npm run source:zip` in `pilot/` to build the worker, exercise the local integration and create a separate source download. The upload dialog takes the standalone plugin ZIP linked above.

## Open before submission

- Use the existing 0.2.1 draft in the intended publisher project. Verify its imported version, portal scans and exact CIMD client ID and redirect URI.
- Exercise consent, all five positive and three negative review scenarios inside ChatGPT, and open the downloaded files. Use two approved real accounts in separate sessions to verify own-file access, denial across accounts, anonymous denial and grant revocation.
- Verify how an ordinary catalog user obtains access. The listing currently describes a restricted pilot. Confirm which build is running on the dedicated public server, along with grant revocation and download expiry on persistent storage.
- Verify the Studio product, support, privacy and terms pages as a guest. Confirm the publisher identity, legal details and approved distribution countries with the owner.
- Provide independent reviewer access in the portal's secure fields, record a real ChatGPT generation and download, and verify reviewer access to the recording. The owner completes personal and legal declarations.

The publisher screenshot establishes draft existence. The portal scan result, client details, submission ID and review decision still require separate evidence.
