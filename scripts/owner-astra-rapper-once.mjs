/** One owner-authorized, fixed, TEXT-ONLY Astra API smoke. NO GPU or fake image-conditioned model. */
import { readFileSync, writeFileSync } from 'node:fs'
import { randomBytes } from 'node:crypto'
import { worldifactAgentApi } from '../server/worldifactAgent.ts'

const input = JSON.parse(readFileSync('ops/OWNER_ASTRA_RAPPER_PAID_ONCE_20261020.json', 'utf8'))
if (process.env.GITHUB_REPOSITORY !== 'teslaeco/WORLDIFACT' ||
  process.env.GITHUB_REF !== 'refs/heads/main' ||
  process.env.GITHUB_EVENT_NAME !== 'push' ||
  process.env.GITHUB_RUN_ATTEMPT !== '1') throw Error('PRODUCTION_ONE_SHOT_REQUIRED')
if (input.operation !== 'OWNER_ASTRA_PLAN_ONCE' ||
  input.sourceMode !== 'TEXT_ONLY_NO_IMAGE_CLAIM' ||
  input.maxModeledAstraUsd !== 0.5 || input.maxGpuCreation !== 0 ||
  input.approvedByOwner !== true || input.allowRetries !== false)
  throw Error('OPERATOR_SCOPE_CHANGED')
const openaiKey = process.env.OPENAI_API_KEY
if (typeof openaiKey !== 'string' || openaiKey.length < 18)
  throw Error('OPENAI_BACKEND_KEY_UNAVAILABLE_NO_POST')

const ephemeralOwnerKey = randomBytes(48).toString('hex')
let reserved = false
const env = {
  OWNER_ACCESS_TOKEN: ephemeralOwnerKey,
  OPENAI_API_KEY: openaiKey,
  OPENAI_MODEL: 'gpt-6-astra',
  WORLDIFACT_AGENT_PAID: 'true',
  ENABLE_PAID_GENERATION: 'true',
  GENERATION_REQUEST_LIMIT: '1',
  GENERATION_EXPIRES_AT: new Date(Date.now() + 60_000 * 30).toISOString(),
  WORLDIFACT_AGENT_PRICE_REVIEW_UNTIL: new Date(Date.now() + 60_000 * 30).toISOString(),
  GENERATION_LIMITER: { limit: async () => ({ success: true }) },
  // The actual cross-run durable reservation is the prior immutable private R2
  // claim; this in-process interface satisfies existing Worker admission for
  // the ONE paid call and cannot create a second request in the same run.
  GENERATION_BUDGET: {
    idFromName: (name) => {
      if (name !== 'worldifact-generation-budget-v1') throw Error('BUDGET_SCOPE_CHANGED')
      return name
    },
    get: () => ({ fetch: async (request) => {
      if (new URL(request.url).pathname !== '/reserve-studio' || reserved)
        return Response.json({ allowed: false, repeated: true }, { status: 409 })
      const content = await request.json()
      if (content.id !== input.operationId) throw Error('OPERATION_CHANGED')
      reserved = true
      return Response.json({ allowed: true, repeated: false })
    }}),
  },
}
const prompt = [
  'Plan one HIGH-QUALITY, owner-GPU-only multi-view character reconstruction for WORLDIFACT AI Shop.',
  'Subject: a stylized sandstone-headed rapper in a dark green loose hoodie, black backward cap,',
  'gold chain, dark baggy cargo trousers, green/cream sneakers, with matching facial expression.',
  'Reference archive SHA-256: ' + input.sourceSha256 + '.',
  'IMPORTANT: no reference image bytes are attached to THIS text-only API smoke.',
  'Do NOT claim to have looked at or reconstructed the four source images.',
  'Do NOT request arbitrary 100k face limits, model asset substitutions or Meshy.',
  'Recommend only licensed native GPU approach. Separate GAME GLB/FBX/PBR 4K/8K and candidate MAKE 200mm.',
  'Identify source R2 upload and visual mask QA as blockers; no runpod job, Blender file or manufacturer quote yet.',
].join(' ')
const request = new Request('https://worldifact.internal/api/agent/plan', {
  method: 'POST',
  headers: { Origin: 'https://worldifact.internal',
    'X-WORLDIFACT-Owner': ephemeralOwnerKey, 'Content-Type': 'application/json' },
  body: JSON.stringify({ operationId: input.operationId, portal: 'ai-game-lab',
    mode: 'live', prompt, references: [] }),
})
const response = await worldifactAgentApi(request, env)
if (!response) throw Error('AGENT_NOT_ROUTED')
const value = await response.json()
if (response.status !== 200 ||
  value.agent !== 'WORLDIFACT_NATIVE_AGENT_P0' ||
  value.provenance?.geometry !== 'NOT_GENERATED' ||
  value.execution?.gpuStarted !== false) {
  const allowed = new Set(['AGENT_PREFLIGHT_UNAVAILABLE','AGENT_INPUT_OVER_BUDGET','AGENT_PAID_RESULT_UNKNOWN_NO_RETRY',
    'AGENT_RESERVATION_UNKNOWN_NO_RETRY','AGENT_DUPLICATE_OR_ALLOWANCE_EXHAUSTED','LIVE_AGENT_NOT_APPROVED'])
  const diagnostic = typeof value.error === 'string' && allowed.has(value.error) ? value.error : 'AGENT_EXECUTION_FAILED'
  console.error(JSON.stringify({status:'NO_GO', reason:diagnostic, paidPostMayHaveOccurred:reserved}))
  process.exitCode = 2
} else {
  writeFileSync('.private-worldifact-agent-result.json', JSON.stringify(value), { encoding:'utf8',mode:0o600,flag:'wx' })
  console.log(JSON.stringify({status:'ASTRA_PAID_PLAN_VALIDATED', agent:value.agent,
    model:value.providerUsage?.model, operationId:input.operationId,
    gpuStarted:false, imageConditioned:false, responseId:value.providerUsage?.responseId,
    inputTokens:value.providerUsage?.inputTokens, outputTokens:value.providerUsage?.outputTokens }))
}
