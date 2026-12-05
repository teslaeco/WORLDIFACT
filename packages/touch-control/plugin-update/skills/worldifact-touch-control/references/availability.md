# Availability and boundaries

Product: **WORLDIFACT Touch Control**. Concept: Sebastian (Planet), WORLDIFACT. The visual reference is the existing **Creator Mouse / Edition Codex Micro 8K** from the WORLDIFACT ten-prompt build. RunIcon is a separate animated-icon project.

## Surfaces

- Verified web demo: https://worldifact.com/tools/touch-control/demo/
- Use the download link presented on that page for the Chromium extension package. It is a separate browser extension, not an automatically installed ChatGPT feature.
- Original mouse showcase: https://worldifact.com/atelier/creator-mouse.html

The demo edits only its own disposable inputs and moves its own page-local cursor. It cannot reach another tab, the browser address bar, operating-system windows, or the ChatGPT cloud browser from a separate phone tab. Do not enter real credentials into the demo.

The Chromium extension uses Manifest V3 with only `activeTab` and `scripting`. It is invoked by the user on a normal webpage and runs in the main frame. It has no persistent all-sites permission, remote command listener, debugger, storage API, analytics, or clipboard reader. A webpage can observe input entered into its own form; this product does not make an untrusted destination safe.

Browser-managed pages, inaccessible frames, native widgets and sites requiring trusted hardware events are outside the supported scope. Android browser support for extensions varies; do not promise extension installation in the user's phone browser. The ordinary web demo does not require installing an extension.

## Managed ChatGPT browser

In the recorded 2 December 2026 session, the host URL policy denied access to internal Chromium settings. No WORLDIFACT extension was installed in that browser. Enabling Developer mode manually did not grant the agent an installation capability. A saved skill or downloadable ZIP does not change this status.

Use a future host-supported input or installation capability only when actually advertised and permitted. Respect a new user request to keep a login tab untouched. Do not turn package code, DevTools, bookmarklets, DOM evaluation, raw CDP, shell commands or another surface into a way around a recorded browser denial.

## Verified demo behavior

On 2 December 2026 the public demo loaded in the ChatGPT cloud browser at a narrow viewport. Manual-style clicks on the visible panel entered ordinary text, Backspace deleted a character, Shift produced an uppercase letter, and switching to Polish enabled the `ą` key. Dragging the touchpad moved its green page-local pointer; its Left click button focused another disposable field. No live credentials or existing authentication tabs were used. This confirms those demo interactions only; extension installation, physical Android touch, protected-field editing and control of other tabs remain unverified.

## References for a user-owned browser

- https://developer.chrome.com/docs/extensions/develop/concepts/activeTab
- https://developer.chrome.com/docs/extensions/reference/api/scripting
- https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world

These describe ordinary Chromium extension behavior, not an entitlement to install in a managed ChatGPT environment. Follow the actual product's current controls and error messages.
