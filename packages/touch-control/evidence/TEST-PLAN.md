# WORLDIFACT Touch Control — independent review plan

Scope: review the standalone same-document demo and the Manifest V3 extension. Do not interact with the live browser or manual login session. Offline checks must not be reported as browser, accessibility-device or extension installation tests.

## Release checks

| Area | Independent checks | Failure condition |
| --- | --- | --- |
| Permissions | Manifest V3; only `activeTab` and `scripting`; user action activates current main frame | Broad host permissions, background page scanning, debugger, remote control, clipboard access, automatic injection |
| Privacy | Trace each field-value read to local editing only; password value getter throws during tests; no text in returned results | Password read, field text in console/events/messages/storage/network, telemetry |
| Passwords | Only direct user gestures; insert/selected replacement without value reads; unsupported native actions fail clearly | Synthesized page events trigger manual-only actions; deletion falls back to reading the secret |
| Focus | Text target and selection survive panel interaction; close returns focus; detached or disabled targets rejected | A key edits another element; document selection changes before target focus is restored |
| Unicode | Emoji, surrogate pairs, combining marks, flags and ZWJ sequences; selected replacement and caret movement | Half-surrogate strings, broken grapheme deletion, wrong UTF-16 offsets |
| Editing events | Respect cancelled `beforeinput`; truthful `input` notification; avoid duplicate edits | Mutation despite cancellation, fake success when unchanged, missing input notification |
| Forms | Enter in multiline text may insert a newline; single-line Enter is a local no-op or documented action | Calling form submission APIs, activating a default submit button, bypassing page validation |
| Touchpad | Coordinate clamping, pointer cancellation, scroll mode, click target excludes control overlay | Lost-pointer motion continues, synthesized privileged interaction, overlay clicks leak into underlying page |
| Accessibility | Named buttons, visible focus, sufficient hit targets, keyboard traversal, labeled modes, readable status | Focus trap, unlabeled icon-only controls, page keyboard globally intercepted, status contains entered text |
| Isolation | Same-document demo; extension main frame only; forbidden browser/system pages unsupported | Claims to control browser settings, another origin, other tabs, system UI or authentication challenges |

## Representative strings and actions

- `A😀B`: move and delete across the emoji using UTF-16 offsets without splitting its surrogate pair.
- `a\u0301b`: backspace removes the complete accented grapheme, not only the combining mark.
- `X👩🏽‍🚀Y`: one backspace removes the complete modified ZWJ emoji.
- `A🇵🇱B`: one deletion removes the flag pair.
- Replace a reversed or nonempty selection; preserve text outside it and place the caret after the inserted grapheme.
- Cancel `beforeinput` for each edit class; verify zero mutation and no success notification.
- Password mock: a `.value` getter throws and increments a counter; insert/replace/refusal paths must leave the count at zero.
- Change focus during a panel gesture, remove the prior target, toggle readonly, then send another action; verify safe refusal.
- Press Enter in a form fixture with a submission counter; verify the counter remains zero.

## Evidence classification

Record code findings, reproducible offline test results and unresolved browser-only checks separately. A packaged extension is not an installed extension. Synthetic events are not evidence of trusted user input, native IME, OS shortcuts or real password-manager behavior. No input values belong in review logs or fixtures taken from the user's session; use invented test strings only.

Official references: [Chrome activeTab](https://developer.chrome.com/docs/extensions/develop/concepts/activeTab), [Chrome scripting](https://developer.chrome.com/docs/extensions/reference/api/scripting), [HTML selection APIs](https://html.spec.whatwg.org/multipage/form-control-infrastructure.html), [MDN setRangeText](https://developer.mozilla.org/en-US/docs/Web/API/HTMLInputElement/setRangeText).
