# Partial guarded plugin overlay

This directory is a **partial update**, not a complete standalone plugin.
It preserves the existing Oracle / WORLDIFACT plugin identity and app mapping,
bumps the supplied manifests to version 1.0.8, and adds the `worldifact-touch-control`
skill, agent metadata and availability reference.

Apply these files only through the authenticated plugin update workflow, after
checking the current plugin identity/version and preserving its other skills,
MCP server configuration, app connections and settings. Do not install this
directory as a replacement for the complete original plugin.

The update documents the published same-page demo and optional Chromium
extension. It neither installs that extension nor grants control of a managed
ChatGPT browser. The availability document preserves the recorded installation
block and the user's request to leave the login tab untouched.

Git stores this reviewable source overlay. Its presence in the repository does
not itself establish that the account's live plugin was updated; that requires
a separate operator receipt.
