# Rapper owner paid pilot: controlled Astra planning and Runpod preflight

**Status: source awaiting CI and one-shot owner marker.** This uses WORLDIFACT's own
OpenAI Platform API billing, not ChatGPT Work. Do not claim an actual 3D model from
a planning API response.

## Scope and receipts

- Source: private four-view zip SHA-256 `80571d593471f06e52635f544b280c2a63e9c490213c2473050fa89742e15e42`,
  **5,190,569 bytes**. Its original local bytes are verified, but the last
  authenticated R2 check reported this exact key as **missing**.
- The separate mask zip SHA-256 `c3c9817bff7785d3153cfc337e6c4187ab13790c03443b5ae7445d80a75a3187`
  is an **unreviewed DRAFT**, not a manufacturing acceptance or license approval.
- Existing Runpod A100 native single-image qualification succeeded previously;
  it is not proof that four-view MapAnything can reconstruct this character.
- The new workflow probes current Runpod and R2 via authenticated **GET** using
  existing secrets. It will **not create a GPU resource** if native image,
  reviewed masks or source admission are missing.
- One paid Astra owner *text-only* plan may run independently from GPU readiness.
  It makes no claim to have seen four private reference images; its purpose is
  to prove a real, owner-controlled Responses function-call and exact usage.
- Input-token preflight and existing API agent policy cap modeled cost to
  **USD 0.50** using conservative long-context prices. Review official prices:
  https://developers.openai.com/api/docs/pricing .
- A fixed operation ID obtains a create-only immutable R2 dispatch claim
  **before** the provider POST. The GitHub workflow is main, push marker-only,
  first attempt, with no silent retries. Ambiguous POST is never repeated.
- Validated plan stored at a private owner-scoped R2 key with full SHA readback.
  GitHub public artifacts contain **readiness flags only**, never reference bytes.
  The plan remains PLANNED. GLB/FBX, real 8K PBR, STL/3MF and supplier quote
  are **NOT GENERATED / NOT VALIDATED**.

## Safe activation steps (completed only upon actual evidence)

1. Review CI on source PR and merge without deploying the protected Worker.
2. Create exactly one marker on main at
   `ops/OWNER_ASTRA_RAPPER_PAID_ONCE_20261020.json`; it triggers the trusted
   GitHub Actions Production job, using already configured OpenAI, Runpod and
   Cloudflare R2 secrets. One-time marker must bind source SHA and USD 0.50.
3. Inspect real provider response ID and token usage, private R2 full-hash receipt,
   and authenticated GPU source readiness before claiming a paid test succeeded.
4. For actual paid four-view 3D model generation, separately deliver exact source
   bytes into private R2, visually review all four masks, install a license-cleared
   immutable MapAnything Apache GPU runtime, run only one approved A100/H100 job,
   persist raw geometry/real textures, QA four views and separately certify MAKE.
5. Do not rerun paid GitHub Actions run `once` after any unknown state. Check
   private claim/plan objects instead. Any active GPU resources require a targeted
   stop/cleanup; the planning test itself provisions none.

## What this does NOT do

It does not invent a live 3D character, disable customer billing, alter Oracle,
reset account credits, deploy Cloudflare, or call an external SaaS 3D generator.
