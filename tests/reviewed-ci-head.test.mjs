import test from 'node:test'
import assert from 'node:assert/strict'
import { requireReviewedCiHead } from '../scripts/require-reviewed-ci-head.mjs'

const head = 'a'.repeat(40)
const branch = 'codex/reviewed-head'
const env = { GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT', GITHUB_SHA: head, REVIEWED_SHA: head,
  GITHUB_REF: 'refs/heads/' + branch,
  GITHUB_EVENT_NAME: 'workflow_dispatch', GITHUB_RUN_ATTEMPT: '1', GITHUB_TOKEN: 'synthetic-ci-fixture-token-only' }
const repository = { full_name: 'teslaeco/WORLDIFACT', id: 1370500974 }
const run = { id: 39542695024, workflow_id: 12345, run_number: 42, run_attempt: 1,
  path: '.github/workflows/ci.yml', head_sha: head, head_branch: branch, event: 'pull_request',
  repository, head_repository: repository, status: 'completed', conclusion: 'success',
  pull_requests: [{ number: 428, head: { sha: head, ref: branch, repo: { id: repository.id } },
    base: { ref: 'main', repo: { id: repository.id } } }] }
const response = runs => Response.json({ total_count: runs.length, workflow_runs: runs })
const denied = /^Error: REVIEWED_HEAD_CI_NOT_VERIFIED$/
const mainEnv = { ...env, GITHUB_REF: 'refs/heads/main' }
const mainRun = { ...run, head_branch: 'main', event: 'push', pull_requests: [] }

test('the exact reviewed head uses one bounded authenticated GET without redirects or writes', async () => {
  let calls = 0
  const result = await requireReviewedCiHead(env, async (url, options) => {
    calls++
    assert.equal(url, `https://api.github.com/repos/teslaeco/WORLDIFACT/actions/runs?head_sha=${head}&event=pull_request&per_page=100`)
    assert.equal(options.method, 'GET'); assert.equal(options.redirect, 'error'); assert.equal(options.body, undefined)
    assert.equal(options.headers.Authorization, `Bearer ${env.GITHUB_TOKEN}`)
    assert.ok(options.signal instanceof AbortSignal)
    return response([{ ...run, private_data: 'must-never-be-returned' }])
  })
  assert.equal(calls, 1)
  assert.deepEqual(result, { status: 'EXACT_HEAD_CI_VERIFIED', readOnly: true })
})

test('wrong repository, stale reviewed head, other events and repeated attempts fail before networking', async () => {
  for (const patch of [{ GITHUB_REPOSITORY: 'other/WORLDIFACT' }, { GITHUB_SHA: 'b'.repeat(40) },
    { GITHUB_REF: undefined }, { GITHUB_REF: 'refs/tags/main' }, { GITHUB_REF: 'refs/pull/428/merge' },
    { GITHUB_REF: 'refs/heads/' }, { GITHUB_REF: 'refs/heads/main\n' },
    { REVIEWED_SHA: '0'.repeat(40), GITHUB_SHA: '0'.repeat(40) }, { REVIEWED_SHA: 'bad' },
    { GITHUB_EVENT_NAME: 'pull_request_target' }, { GITHUB_EVENT_NAME: 'push' }, { GITHUB_RUN_ATTEMPT: '2' },
    { GITHUB_TOKEN: undefined }, { GITHUB_TOKEN: 'synthetic\ncredential-not-valid' }]) {
    let calls = 0
    await assert.rejects(requireReviewedCiHead({ ...env, ...patch }, async () => { calls++; return response([run]) }), denied)
    assert.equal(calls, 0)
  }
})

test('stale CI, fork CI and a PR targeting another repository or base do not establish authority', async () => {
  for (const patch of [{ head_sha: 'b'.repeat(40) }, { event: 'push' }, { head_branch: 'other' }, { head_branch: undefined },
    { repository: { ...repository, full_name: 'fork/WORLDIFACT' } },
    { head_repository: { id: 7, full_name: 'fork/WORLDIFACT' } },
    { head_repository: { ...repository, id: 7 } }, { pull_requests: [] },
    { pull_requests: [{ ...run.pull_requests[0], head: { ...run.pull_requests[0].head, repo: { id: 7 } } }] },
    { pull_requests: [{ ...run.pull_requests[0], head: { ...run.pull_requests[0].head, sha: 'b'.repeat(40) } }] },
    { pull_requests: [{ ...run.pull_requests[0], head: { ...run.pull_requests[0].head, ref: 'other' } }] },
    { pull_requests: [{ ...run.pull_requests[0], head: { sha: head, repo: { id: repository.id } } }] },
    { pull_requests: [{ ...run.pull_requests[0], base: { ref: 'main', repo: { id: 7 } } }] },
    { pull_requests: [{ ...run.pull_requests[0], base: { ref: 'other', repo: { id: repository.id } } }] }]) {
    await assert.rejects(requireReviewedCiHead(env, async () => response([{ ...run, ...patch }])), denied)
  }
})

test('a main dispatch requires successful exact-head push CI from the same main repository', async () => {
  let calls = 0
  const result = await requireReviewedCiHead(mainEnv, async (url, options) => {
    calls++
    assert.equal(url, `https://api.github.com/repos/teslaeco/WORLDIFACT/actions/runs?head_sha=${head}&event=push&per_page=100`)
    assert.equal(options.method, 'GET'); assert.equal(options.redirect, 'error'); assert.equal(options.body, undefined)
    return response([mainRun])
  })
  assert.equal(calls, 1)
  assert.deepEqual(result, { status: 'EXACT_HEAD_CI_VERIFIED', readOnly: true })
  for (const patch of [{ head_sha: 'b'.repeat(40) }, { head_branch: branch }, { head_branch: undefined },
    { event: 'pull_request', pull_requests: run.pull_requests },
    { repository: { ...repository, full_name: 'fork/WORLDIFACT' } },
    { head_repository: { ...repository, id: 7 } }, { head_repository: { ...repository, full_name: 'fork/WORLDIFACT' } }])
    await assert.rejects(requireReviewedCiHead(mainEnv, async () => response([{ ...mainRun, ...patch }])), denied)
  await assert.rejects(requireReviewedCiHead(env, async () => response([mainRun])), denied)
})

test('an older success never masks a newer non-successful CI run even when the API ordering changes', async () => {
  for (const [context, earlier] of [[env, run], [mainEnv, mainRun]]) {
    for (const [status, conclusion] of [['queued', null], ['in_progress', null],
      ...['failure', 'cancelled', 'timed_out', 'action_required', 'neutral', 'skipped'].map(value => ['completed', value])]) {
      const latest = { ...earlier, id: earlier.id + 1, run_number: earlier.run_number + 1, status, conclusion }
      for (const runs of [[earlier, latest], [latest, earlier]])
        await assert.rejects(requireReviewedCiHead(context, async () => response(runs)), denied)
    }
  }
})

test('the latest completed successful rerun is accepted after the previous CI failed', async () => {
  for (const [context, latest] of [[env, run], [mainEnv, mainRun]]) {
    const failed = { ...latest, id: latest.id - 1, run_number: latest.run_number - 1, conclusion: 'failure' }
    assert.deepEqual(await requireReviewedCiHead(context, async () => response([failed, { ...latest, run_attempt: 2 }])),
      { status: 'EXACT_HEAD_CI_VERIFIED', readOnly: true })
  }
})

test('unrelated green workflows and incomplete or ambiguous CI evidence are refused', async () => {
  const bodies = [null, [], {}, { total_count: 0, workflow_runs: [] },
    { total_count: 101, workflow_runs: [run] }, { total_count: 2, workflow_runs: [run] },
    { total_count: 1, workflow_runs: [null] }, { total_count: 1, workflow_runs: [{}] },
    { total_count: 1, workflow_runs: [{ ...run, path: '.github/workflows/other.yml' }] },
    { total_count: 2, workflow_runs: [run, run] },
    { total_count: 2, workflow_runs: [run, { ...run, id: run.id + 1 }] },
    { total_count: 2, workflow_runs: [run, { ...run, id: run.id + 1, run_number: 43, workflow_id: 99 }] }]
  for (const body of bodies)
    await assert.rejects(requireReviewedCiHead(env, async () => Response.json(body)), denied)
  for (const patch of [{ id: 0 }, { workflow_id: null }, { run_attempt: 0 }, { run_number: '42' },
    { status: 'in_progress', conclusion: 'success' }])
    await assert.rejects(requireReviewedCiHead(env, async () => response([{ ...run, ...patch }])), denied)
})

test('network errors and invalid or oversized replies expose only a fixed failure code', async () => {
  await assert.rejects(requireReviewedCiHead(env, async () => { throw new Error('private upstream error/token') }), denied)
  const replies = [new Response('private', { status: 403 }), new Response('private', { status: 302 }),
    new Response('private', { headers: { 'content-type': 'text/html' } }),
    new Response('private', { headers: { 'content-type': 'application/json' } }),
    new Response('{}', { headers: { 'content-type': 'application/json', 'content-length': String(2 * 1024 * 1024 + 1) } }),
    new Response(' '.repeat(2 * 1024 * 1024 + 1), { headers: { 'content-type': 'application/json' } })]
  for (const reply of replies)
    await assert.rejects(requireReviewedCiHead(env, async () => reply), denied)
})
