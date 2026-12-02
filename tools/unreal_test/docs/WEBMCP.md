# Optional browser agent tools

The isolated gallery exposes three local tools when the browser's native WebMCP API is available. The integration uses `document.modelContext`, with the documented older `navigator.modelContext` fallback, awaits tool registration and releases registrations with an AbortController. It does not create an HTTP/SSE MCP server, alter a browser flag, or install a polyfill. Unsupported browsers retain the ordinary gallery and display that agent tools are unavailable.

| Tool | Effect |
| --- | --- |
| `worldifact_gallery_catalog` | Read public model counts, sizes and current selection |
| `worldifact_gallery_inspect_asset` | Read one asset's material limitations, hashes and view list |
| `worldifact_gallery_select_view` | Select an existing rendered view in this tab, without loading the GLB or changing persistent data |

The first two tools declare `readOnlyHint: true`. Selecting a view changes local presentation, so that tool correctly declares `readOnlyHint: false` and `consequentialHint: false`. Every tool accepts only its explicit arguments and known asset/view identifiers. No tool starts GPU jobs, uses credentials, submits generation, downloads a full model, changes server state or accepts a remote URL.

`agent-manifest.json` is a project-specific discovery document beneath `/test-unreal-worldifact/`; it is not presented as a standardized MCP server manifest. No root `.well-known` route changes. `catalog.json` remains readable independently of browser API support.

Model selection now shows a rendered view first. Full GLB loading requires the separate **Load 3D** button, which displays the actual file size. This preserves high-detail downloadable geometry while avoiding automatic large-model transfers. WebMCP view selection shares that same image-only path.

Run `node tests/unreal_test/webmcp.test.mjs` for argument validation, read/selection behavior, cancellation, API availability and registration cleanup against a stub API. A passing stub test is not a real browser registration or agent execution result. Check the visible `#agent-status` on the deployed page and record actual browser support separately.

Official Chrome documentation checked on December 2, 2026:

- https://developer.chrome.com/docs/ai/webmcp/imperative-api
- https://developer.chrome.com/docs/ai/webmcp/updates

The update notes explain the move to `document.modelContext` and asynchronous registration. The imperative documentation defines annotation semantics and AbortSignal-based registration cleanup. These APIs are evolving, so future changes should be checked against those primary sources.

Live browser result: the root's native tool discovery returned no available WebMCP tools, and the footer reported that the browser API was unavailable. The deployed module and public JSON document are present, but native agent registration/execution is not verified in this browser. Image-first selection and the displayed sampler/loom file sizes were verified through the normal UI.
