/** Pre-secret, GET-only check for the exact owner-reviewed commit's latest CI.
 * This confirms CI evidence only; the caller is responsible for source review.
 */
import { pathToFileURL } from 'node:url'

const REPOSITORY = 'teslaeco/WORLDIFACT'
const CI_PATH = '.github/workflows/ci.yml'
const SHA = /^[a-f0-9]{40}$/
const BRANCH_REF = /^refs\/heads\/([A-Za-z0-9][A-Za-z0-9._/-]*)$/
const MAX_BYTES = 2 * 1024 * 1024
const refused = () => new Error('REVIEWED_HEAD_CI_NOT_VERIFIED')
const record = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const positive = value => Number.isSafeInteger(value) && value > 0

async function boundedJson(response) {
  const length = response.headers.get('content-length')
  if (response.status !== 200 || response.redirected ||
      !/^application\/json(?:\s*;|$)/i.test(response.headers.get('content-type') ?? '') ||
      length !== null && (!/^\d+$/.test(length) || Number(length) > MAX_BYTES)) throw refused()
  const reader = response.body?.getReader()
  if (!reader) throw refused()
  let count = 0, text = ''
  const decoder = new TextDecoder('utf-8', { fatal: true })
  try {
    for (;;) {
      const chunk = await reader.read()
      if (chunk.done) break
      count += chunk.value.byteLength
      if (count > MAX_BYTES) throw refused()
      text += decoder.decode(chunk.value, { stream: true })
    }
    return JSON.parse(text + decoder.decode())
  } finally { await reader.cancel().catch(() => {}) }
}

function trustedRun(run, head, branch, event) {
  if (!record(run) || run.path !== CI_PATH || run.head_sha !== head || run.head_branch !== branch || run.event !== event ||
      !positive(run.id) || !positive(run.workflow_id) || !positive(run.run_number) || !positive(run.run_attempt) ||
      !record(run.repository) || run.repository.full_name !== REPOSITORY || !positive(run.repository.id) ||
      !record(run.head_repository) || run.head_repository.full_name !== REPOSITORY ||
      run.head_repository.id !== run.repository.id ||
      !Array.isArray(run.pull_requests) || run.pull_requests.length > 100) throw refused()
  if (event === 'push') return run
  const associated = run.pull_requests.some(pr => record(pr) && positive(pr.number) &&
    pr.head?.sha === head && pr.head?.ref === branch && pr.head?.repo?.id === run.repository.id &&
    pr.base?.ref === 'main' && pr.base?.repo?.id === run.repository.id)
  if (!associated) throw refused()
  return run
}

export async function requireReviewedCiHead(env, fetcher = fetch) {
  let response
  try {
    const head = env.REVIEWED_SHA, token = env.GITHUB_TOKEN
    const branch = typeof env.GITHUB_REF === 'string' ? BRANCH_REF.exec(env.GITHUB_REF)?.[1] : undefined
    if (env.GITHUB_REPOSITORY !== REPOSITORY || env.GITHUB_EVENT_NAME !== 'workflow_dispatch' ||
        env.GITHUB_RUN_ATTEMPT !== '1' || typeof head !== 'string' || !SHA.test(head) ||
        head === '0'.repeat(40) || env.GITHUB_SHA !== head || !branch || env.GITHUB_REF !== 'refs/heads/' + branch ||
        typeof token !== 'string' || token.length < 20 || token.length > 4096 || !/^[A-Za-z0-9_.-]+$/.test(token)) throw refused()
    const event = branch === 'main' ? 'push' : 'pull_request'
    // The API host and repository are fixed; no caller-supplied URL receives the token.
    response = await fetcher(`https://api.github.com/repos/${REPOSITORY}/actions/runs?head_sha=${head}&event=${event}&per_page=100`, {
      method: 'GET', redirect: 'error', signal: AbortSignal.timeout(15000),
      headers: { Authorization: `Bearer ${token}`, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28' },
    })
    const body = await boundedJson(response)
    if (!record(body) || !Number.isSafeInteger(body.total_count) || body.total_count < 1 || body.total_count > 100 ||
        !Array.isArray(body.workflow_runs) || body.workflow_runs.length !== body.total_count ||
        body.workflow_runs.some(run => !record(run) || typeof run.path !== 'string')) throw refused()
    const runs = body.workflow_runs.filter(run => run.path === CI_PATH).map(run => trustedRun(run, head, branch, event))
    if (!runs.length || new Set(runs.map(run => run.id)).size !== runs.length ||
        new Set(runs.map(run => run.workflow_id)).size !== 1 ||
        new Set(runs.map(run => run.run_number)).size !== runs.length) throw refused()
    // An older green run cannot override a newer pending, cancelled or failed run.
    const latest = runs.reduce((a, b) => a.run_number > b.run_number ? a : b)
    if (latest.status !== 'completed' || latest.conclusion !== 'success') throw refused()
    return { status: 'EXACT_HEAD_CI_VERIFIED', readOnly: true }
  } catch {
    if (response?.body && !response.body.locked) await response.body.cancel().catch(() => {})
    throw refused()
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try { console.log(JSON.stringify(await requireReviewedCiHead(process.env))) }
  catch { console.error(JSON.stringify({ status: 'REVIEWED_HEAD_CI_NOT_VERIFIED', readOnly: true })); process.exitCode = 1 }
}
