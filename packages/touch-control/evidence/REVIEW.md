# WORLDIFACT Touch Control — independent review

Status: **PASS for source review and offline release checks; actual browser installation and input remain unverified.**

The review uses source inspection, Node tests and a mocked extension service worker. It does not install an extension, interact with the user's login session or certify browser/native input behavior.

## Verified

- Manifest V3 grants exactly `activeTab` and `scripting`. There are no host permissions, automatic content scripts, external messaging, debugger, storage, clipboard or download permissions.
- The action listener injects ordered local scripts into the isolated main frame. Restricted-page errors produce fixed text, not the original exception, URL or page values.
- The panel uses a closed shadow root, manual trusted-event checks and locally authored UI. Source inspection found no telemetry, networking, value logging or persistent storage.
- Password and explicitly protected fields are handled without reading `.value`; independent throwing-getter tests cover insertion, selected deletion, Home/End and native-deletion refusal. Protected synthetic input events have no text payload.
- Canceled `beforeinput` and changes to focus, readonly state, type or connectivity prevent the tested edits. Enter does not submit a single-line form.
- Grapheme-aware deletion covers surrogate-pair emoji, combining marks, emoji modifiers/ZWJ and flags. Shift/Caps and stale/multiple pointer cancellation pass their independent tests.
- The plugin instructions accurately distinguish the demo, downloadable package, installed extension and verified input; they do not promise installation on a managed host or allow bypassing a denial.
- Native-edit status reports that a command was sent and asks the user to check the result, rather than claiming that a secret field definitely changed.
- The standalone deployment redirects to `/tools/touch-control/demo/`, retaining the reviewed relative asset URLs. Its explicit static allowlist, host and method guards, response MIME types, byte identity, CSP restrictions and absence of external fetch/bindings passed source review and local transport tests.

## Findings resolved before the reviewed release

| Finding | Verified resolution |
|---|---|
| Home/ArrowUp on a blank first line jumped from offset 0 to 1 | Zero and first-line boundary guards; independent regression passes |
| `setRangeText` ignored `maxLength` | Public insertion rejects an over-limit complete grapheme; protected length-limited insertion uses a native edit or refuses without reading contents |
| `beforeinput` could change the limit after checking it | Limit snapshot and abort on mutation, including protected fields; regression passes |
| A page could change ordinary contents during `beforeinput` | Snapshot comparison prevents applying the stale edit |
| Throwing page methods could escape the edit handler | Fixed-text refusal; regression confirms arbitrary exception text is not returned |
| Keyboard/assistive activation lost the panel key focus | Code preserves the page selection and restores the corresponding panel key for keyboard activation |
| Closing the panel could leave focus on a removed node/body | Code restores the last valid visible target before teardown |
| Focusable touchpad had no keyboard behavior | Trusted arrows move, Space clicks, Page Up/Down scroll; accessible instructions added |
| Navigation controls had symbol-only labels | Navigation/deletion keys now have descriptive accessible names |
| Email input lacked an edit path | Native-only manual insert/delete; no null selection coercion or range fallback; no-read regression passes |
| Eleven-symbol row had narrow phone targets | Symbol row splits below 480 px; real-device layout remains unverified |
| Demo asset URLs assumed `/demo/` | Deployment redirects to `/demo/`; relative paths preserved |

Final independently executed results:

- **26/26 Node/VM tests passed**: 19 editor regressions and 7 manifest/service-worker/key-state/gesture tests.
- **9/9 Python builder tests and 6/6 Node/real local HTTP tests passed** for the separate static deployment.
- `node --check` passed for the final control script.

No remaining source-level release blocker was found within this scope. The test implementations are `independent-editing.test.cjs` and `independent-surface.test.cjs`; reviewed source hashes are in `review-receipt.json`. These results do not turn mocked browser APIs into a real browser test.

## Remaining real-device checks

Installation on an ordinary user-owned Chromium browser, actual focus/selection behavior, native protected/email editing, framework-controlled inputs, screen readers, IME, password managers, touch hardware, narrow viewport rendering and destination-site trusted-event constraints remain unverified. A separate demo cannot control another origin, browser chrome, native dialogs, the operating-system cursor or an unrelated remote browser session.
