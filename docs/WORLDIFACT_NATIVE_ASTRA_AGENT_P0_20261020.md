# WORLDIFACT native GPT-6 Astra Agent P0

**2026-10-20 — Source implementation.** A server-side, owner-only OpenAI API agent. This is not ChatGPT Work and does not buy model generations from Meshy.

## Routes

The API is served by the existing Cloudflare Worker. GET /api/agent requires the existing X-WORLDIFACT-Owner token and reports feature availability. POST /api/agent/plan also requires a same-origin Origin and application/json. Send an operationId (new v4 UUID), portal (one of the existing five IDs), mode (demo or live), prompt (8–2400 characters), and optionally up to four image references labelled by viewpoint. Images use the existing source-checked, combined 6MB data-URI reference contract. This does not publicly host reference photos.

Demo is zero-provider, deterministic and plainly labelled MOCK. Live requires the backend secret OPENAI_API_KEY and uses model gpt-6-astra with Responses API tool calling. Astra must invoke the strict propose_worldifact_plan tool exactly once and the server independently validates its arguments. No arbitrary command execution or external cloud function is exposed to the model.

An authenticated preflight uses POST /v1/responses/input_tokens to count images, tools and text, then rejects requests over 8,000 input tokens. With up to 2,600 output tokens, admission uses a conservative USD 20 input / USD 75 output per million token envelope with a max modelled USD 0.50. This is **an estimate, not a guaranteed provider invoice cap**. Require a fresh official API price review before allowing paid mode.

Before one paid POST, the same existing GenerationBudget durable object reserves the operation UUID through /reserve-studio, so duplicate IDs fail. A shared Generation Limiter prevents burst requests. Provider timeouts and ambiguous payment outcomes are never retried automatically; usage details are returned only with owner-authorized replies. No customer point ledger is modified by this owner-only route.

## Quality and production scope

The agent plans GAME geometry as separate GLB/FBX, texture files with baseColor/normal/roughness/metallic/AO targeted at 4K/8K where real source detail warrants them, and a separate MAKE candidate (STL/3MF after independent geometry, dimensional, slicing and vendor validation). All actual file statuses are PLANNED / NOT_GENERATED; no GPU inference, Oracle job, real quote, upload, order or manufacturing approval is implied.

The model cannot directly start Runpod or install Oracle. That needs a separately reviewed executor that binds ownership, full source SHA, approved licensed checkpoint, paid provider cost, resource teardown, persisted private R2 output and a human-approved transition. This prevents an agent hallucination from making expensive changes.

## Deployment

The immutable existing wrangler.jsonc keeps ENABLE_PAID_GENERATION=false. Agent paid gates are intentionally absent and therefore fail closed. No production config or release hash was changed. No merge can enable paid calls. To activate after review and deployment, keep OPENAI_API_KEY in a Cloudflare secret (never a VITE variable), enable WORLDIFACT_AGENT_PAID through a separately approved protected release and set a freshly reviewed price expiry, with the existing GenerationBudget and GenerationLimiter present.

Example JSON body (owner must also supply same-origin Origin and X-WORLDIFACT-Owner headers):

    {
      "operationId": "12345678-1234-4234-8234-123456789abc",
      "portal": "ai-game-lab",
      "mode": "demo",
      "prompt": "Create a detailed sandstone rapper with separate 4K/8K PBR and a 200mm MAKE design."
    }

## Status

Source implementation and tests are in PR review. Tests use a mock OpenAI provider, test the real Worker routing, validate the cost-count-reserve-POST order and duplicate/ambiguous outcomes. Live OpenAI API spending, Runpod inference, Oracle service installation, production deployment, and production assets are not yet verified. A green CI check must not be mistaken for a paid 3D model.
