---
name: worldifact-touch-control
description: Help users open and use the WORLDIFACT on-screen keyboard and touchpad when a phone, remote browser, or missing physical keyboard makes typing difficult. Also use for WORLDIFACT Keyboard, Creator Mouse, Codex Mouse, Polish character keys, and touch accessibility requests.
---

# WORLDIFACT Touch Control

Help the user operate the WORLDIFACT keyboard and touchpad manually. Attribute the product concept to Sebastian (Planet) and use the WORLDIFACT branding. This is a user input aid, not an agent credential tool.

## Open the correct surface

- Use the verified demo and extension links in `references/availability.md`.
- Explain that the web demo controls only its own page. Opening it beside another website does not give it control over that website or a separate remote browser session.
- On a user-owned Chromium browser that permits extensions, use the packaged extension only after an explicit user activation. It requests temporary access to the active page, not persistent access to all sites.
- For a managed ChatGPT cloud browser, use only a currently documented host installation or input capability. The plugin's presence is not proof that Chrome extensions can be installed there. If installation/settings are denied, stop that route and state the actual limitation. Do not use DevTools, injected scripts, bookmarklets, raw CDP, shell access, another browser, or alternate URLs to evade a denial.
- Distinguish a saved plugin skill, a downloaded browser-extension package, an installed extension, a visible keyboard, and a successfully tested input. Report only the state actually verified.

## Guide manual use

Have the user select an editable field, then open the WORLDIFACT panel and press its keys. Use the Polish characters, Shift/Caps, symbols, navigation and delete controls as needed. The touchpad moves a page-local indicator; explain its supported clicks and scrolling using the current product controls. It does not move the operating-system pointer or operate the address bar, browser settings, native dialogs, or cross-origin frames.

For passwords, passkeys, verification codes, or account selection, keep the user in control. Never request secrets in chat, copy them into tool calls, read field values into the model, expose them in screenshots/logs, or treat this keyboard as a replacement for the host's secure authentication mechanism. Use the supported browser-auth capability when the task requires agent-assisted sign-in. Do not automatically submit forms.

If the page rejects synthetic input, uses an unsupported field, or hosts the field inside an inaccessible frame, state the limitation and retain the user's data and session. Do not claim compatibility with every site or add broad permissions as a silent workaround.

## Verify without secrets

Use only a disposable test field and non-sensitive sample text to check focus retention, Polish characters, cursor navigation, deletion, and touchpad behavior. Clear the test content afterward. Do not inspect a live secret field. Preserve existing login tabs when the user asks to keep them open, and return manual control through the host's documented handoff when available.
