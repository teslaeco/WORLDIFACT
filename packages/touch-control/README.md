# WORLDIFACT Touch Control — beta

Concept: **Sebastian / Planet**. The lightweight panel extends the idea of our **Creator Mouse / Edition Codex Micro** with an on-screen keyboard and a DOM pointer. It is not RunIcon and does not replace the physical mouse model.

## Try the webpage

Serve this folder with a static HTTP server, for example `python -m http.server 8080`, then open `http://localhost:8080/`. Click **Open touch controls**. The demo focuses its practice textarea first. Use made-up test content only; never put real credentials into the demonstration.

- EN/PL switches the letter layout and selected interface labels; PL includes `ąęłóśćżźń`.
- Shift is a one-shot modifier for typing; Caps stays on. Shift plus arrows extends selection.
- Backspace/Delete respect grapheme boundaries in ordinary fields, including emoji and combining accents. Home/End and arrows move the caret; Tab moves between visible page controls. Virtual Enter inserts a newline in a textarea and never submits a single-line form.
- Drag the touchpad to move the green proxy pointer; tap or press **Left click** to send a DOM click. Scroll mode changes dragging to scrolling at the pointer; separate scroll buttons are available.
- With the touchpad focused, arrow keys move the proxy, Space clicks, and Page Up/Down scroll.
- Minimize with **−**, choose a different page field, then expand with **+**. The panel retains the chosen target and caret without displaying its contents. Close with **×**.

The panel stays within 65% of the viewport height and scrolls internally. Buttons retain keyboard focus after activation. All input is ephemeral: WORLDIFACT does not store or send typed text. Entered content remains available to the page itself, as it does with ordinary typing.

## Install on your own Chromium browser

1. Download `worldifact-touch-control-extension.zip` and extract it to a local folder.
2. In your own Chrome/Chromium, open the extensions page, enable Developer mode, choose **Load unpacked**, and select the extracted folder containing `manifest.json`.
3. Open an ordinary webpage and click the WORLDIFACT extension action. Click it again or the panel's close button to remove the panel.

**Installation into ChatGPT-hosted, managed or policy-restricted cloud browsers is unsupported.** This package does not change browser security policy or provide a workaround. Nothing was installed into such a browser during preparation.

The MV3 manifest grants only `activeTab` and `scripting`. Injection occurs only after the user clicks the extension action, into frame 0 in the isolated world. There are no broad host permissions, background content scripts, debugger/remote-execution permissions, telemetry, network calls, clipboard access, downloads of executable code, or text storage. An injection failure displays fixed badge/title metadata rather than logging the page URL or exception text.

## Editing and privacy limits

Ordinary native `text`, `search`, `url`, `tel` inputs and textareas use range editing and cancellable `beforeinput`. Page code can refuse an edit. Read-only, disconnected and unsupported controls are refused. Rich/contenteditable editors, number controls, shadow-root inputs and iframe content are not supported in this beta.

Email fields have no standard range-selection API. They use native editor commands only when the browser accepts them; failure asks for the device keyboard rather than guessing a replacement range.

For password fields and fields marked with sensitive autocomplete hints, the extension never reads `.value` or selected text. Manual insertion and selected deletion use range positions. Home/End clamp the selection without reading contents. Collapsed deletion, and insertion into a length-limited protected field, rely on the native editor; if it refuses, use your device keyboard. Protected-field arrows are deliberately unsupported. The deprecated native `execCommand` fallback is restricted to `insertText`, `delete` and `forwardDelete`; it is never used for clipboard access or HTML insertion. Browser native events may contain the characters the user just entered; the extension does not inspect or store them.

The panel shows only an element kind/type or a protected-field label. It never echoes field values, label text, credentials, DOM HTML or screenshots. Actual on-panel typing and touchpad activation require trusted user events. There is no API for a remote agent to type through the panel.

## Honest pointer boundary

The proxy is an overlay inside the page viewport, **not the OS cursor**. DOM mouse events remain untrusted. Some websites, canvases, custom controls, security prompts, popups and file pickers require real hardware/trusted input and will ignore them. Clicking may focus a field without positioning its caret exactly at that pixel; use the supported editing keys. Cross-origin or same-origin iframe contents are excluded. Browser tabs, address bar, settings, extension installation and operating-system windows cannot be controlled by this tool.

## Verification

Node tests cover Unicode graphemes, ranges, selection extension, focus restoration, cancelled or changed targets, protected fields with throwing value getters, length limits, Enter no-submit, key state, pointer cancellation and the exact extension permission/injection contract. They are offline logic/API-contract tests, not evidence of an installed extension or a real touch device. Actual Chromium installation, native editor behavior, assistive technology and mobile interaction remain **runtime verification pending**.

Run the bundled tests with `node --test tests/*.test.cjs`. Syntax-check the four extension scripts and demo script with `node --check`. `VALIDATION.json` records actual performed checks; the browser/GPU/installation flags remain false.

## Primary API references

- [Chrome activeTab](https://developer.chrome.com/docs/extensions/develop/concepts/activeTab)
- [Chrome scripting](https://developer.chrome.com/docs/extensions/reference/api/scripting)
- [Chrome action](https://developer.chrome.com/docs/extensions/reference/api/action)
- [MDN setRangeText](https://developer.mozilla.org/en-US/docs/Web/API/HTMLInputElement/setRangeText)
- [MDN selectionStart supported input types](https://developer.mozilla.org/en-US/docs/Web/API/HTMLInputElement/selectionStart)
- [MDN execCommand limitations/deprecation](https://developer.mozilla.org/en-US/docs/Web/API/Document/execCommand)

References checked 2 December 2026. Runtime compatibility must be established on the user's actual browser; no browser policy was bypassed.
