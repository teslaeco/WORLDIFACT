import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile, mkdtemp, mkdir, rm, symlink, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { MANIFEST, OWNER, IMAGE, DISPATCH_SOURCE_PATHS, IMAGE_SOURCE_GIT_BLOBS, gitBlob,
  validateApproval, readRepositoryFile, main } from '../scripts/check-general3d-operator-approval.mjs'

const approval = JSON.parse(await readRepositoryFile(MANIFEST))
const sources = new Map(await Promise.all([...DISPATCH_SOURCE_PATHS, ...Object.keys(IMAGE_SOURCE_GIT_BLOBS)].map(async path => [path, await readRepositoryFile(path)])))
const env = { GITHUB_REPOSITORY: 'teslaeco/WORLDIFACT', GITHUB_REF: 'refs/heads/main', GITHUB_EVENT_NAME: 'workflow_dispatch',
  GITHUB_RUN_ATTEMPT: '1', GITHUB_SHA: 'a'.repeat(40), REVIEWED_SHA: 'a'.repeat(40),
  GENERAL3D_CONFIRMATION: 'ONE-GENERAL3D-H100-MAX-6USD', GENERAL3D_SCOPE: OWNER, GENERAL3D_JOB_ID: '12345678-1234-4123-8123-123456789abc' }
const fresh = () => structuredClone(approval)
function reader(manifest = fresh(), altered = new Map()) {
  return async path => {
    if (path === MANIFEST) return Buffer.from(JSON.stringify(manifest))
    if (!sources.has(path)) throw new Error('unexpected source path')
    return altered.get(path) ?? sources.get(path)
  }
}
async function run({ manifest = fresh(), changed = {}, readSource = reader(manifest) } = {}) {
  const writes = [], output = []
  const code = await main({ ...env, ...changed }, { readSource, writeOutputs: async value => writes.push(value), output: value => output.push(value) })
  return { code, writes, output }
}

test('reviewed historical native qualification permits only the first owner pilot and makes no new inference claim', async () => {
  const result = await run(); assert.equal(result.code, 0); assert.equal(result.writes.length, 1)
  assert.match(result.writes[0], new RegExp('^image=' + IMAGE.replaceAll('.', '\\.') + '\n'))
  assert.match(result.writes[0], /\nlicenses=true\nsm90=true\n/)
  assert.match(result.writes[0], /\ndispatch_script_sha=[a-f0-9]{40}\napproval_manifest_sha256=[a-f0-9]{64}\n$/)
  assert.deepEqual(result.output, [{ verified: true, decision: 'GO_OWNER_ONLY_FIRST_PILOT', genericInferenceVerified: false }])
  assert.equal(approval.evidence.qualification.nativeSm90, 'inherited-qualified')
  assert.equal(approval.evidence.qualification.exactGenericInference, 'unverified-first-authorized-pilot')
  assert.equal(approval.evidence.qualification.freshGpuQualificationClaimed, false)
  assert.equal(approval.evidence.qualification.globalGenerationEnabled, false)
})

test('every dispatcher, reservation, source preparer and CI guard byte is pinned before secret use', async () => {
  for (const path of DISPATCH_SOURCE_PATHS) {
    const modified = Buffer.concat([sources.get(path), Buffer.from('\n# changed\n')])
    const result = await run({ readSource: reader(fresh(), new Map([[path, modified]])) })
    assert.equal(result.code, 1, path); assert.deepEqual(result.writes, [], path)
    assert.equal(result.output[0].code, 'APPROVAL_SOURCE_BYTES_CHANGED', path)
  }
})

test('the built image source cannot be replaced by updating only the manifest hash', async () => {
  for (const path of Object.keys(IMAGE_SOURCE_GIT_BLOBS)) {
    const manifest = fresh(), changed = Buffer.concat([sources.get(path), Buffer.from('\n# changed\n')])
    manifest.imageSourceGitBlobs[path] = gitBlob(changed)
    const result = await run({ manifest, readSource: reader(manifest, new Map([[path, changed]])) })
    assert.equal(result.code, 1, path); assert.deepEqual(result.writes, [])
    assert.equal(result.output[0].code, 'APPROVAL_MANIFEST_INVALID')
  }
})

test('NO_GO, missing pins, other owner, enlarged budget and invented evidence emit no approval outputs', async () => {
  for (const change of [value => { value.decision = 'NO_GO' }, value => { delete value.dispatchSourceGitBlobs['tools/general3d/operator_budget.py'] },
    value => { value.ownerScopeSha256 = 'b'.repeat(64) }, value => { value.limits.providerCapCents = 9900 },
    value => { value.evidence.nativeExecution.providerStatus = 'QUEUED' }, value => { value.evidence.imageBuild.image = IMAGE.replace('71ef', '72ef') },
    value => { value.evidence.qualification.exactGenericInference = 'verified' }, value => { value.evidence.qualification.freshGpuQualificationClaimed = true },
    value => { value.dispatchSourceGitBlobs['../../private'] = 'a'.repeat(40) }]) {
    const manifest = fresh(); change(manifest)
    const result = await run({ manifest }); assert.equal(result.code, 1); assert.deepEqual(result.writes, [])
  }
})

test('a fork, branch, retry, wrong event, stale reviewed SHA and foreign job scope fail before reading source', async () => {
  for (const changed of [{ GITHUB_REPOSITORY: 'fork/WORLDIFACT' }, { GITHUB_REF: 'refs/heads/other' }, { GITHUB_RUN_ATTEMPT: '2' },
    { GITHUB_EVENT_NAME: 'push' }, { REVIEWED_SHA: 'b'.repeat(40) }, { GENERAL3D_SCOPE: 'b'.repeat(64) },
    { GENERAL3D_JOB_ID: 'bad-id' }, { GENERAL3D_CONFIRMATION: 'OWNER-ACCOUNT-READ-ONLY' }]) {
    let read = false
    const result = await run({ changed, readSource: async () => { read = true; throw new Error('must not read') } })
    assert.equal(read, false); assert.equal(result.code, 1); assert.deepEqual(result.writes, [])
    assert.equal(result.output[0].code, 'APPROVAL_CONTEXT_INVALID')
  }
})

test('unreadable or malformed manifest and output failure remain status-only without leaking diagnostics', async () => {
  for (const readSource of [async () => { throw new Error('private.example.invalid?secret=private-value') }, async () => Buffer.from('{broken')]) {
    const result = await run({ readSource }); assert.equal(result.code, 1); assert.deepEqual(result.writes, [])
    assert.deepEqual(result.output, [{ verified: false, decision: 'NO_GO', code: 'APPROVAL_UNAVAILABLE' }])
  }
  const output = []
  assert.equal(await main(env, { readSource: reader(), writeOutputs: async () => { throw new Error('private filesystem path') }, output: value => output.push(value) }), 1)
  assert.equal(JSON.stringify(output).includes('private'), false)
})

test('source files are regular local files; symlink substitutions and traversal are rejected', async () => {
  const root = await mkdtemp(join(tmpdir(), 'general3d-approval-test-'))
  const relative = 'tools/general3d/runpod_once.py', path = join(root, relative)
  try {
    await mkdir(dirname(path), { recursive: true }); await writeFile(path, sources.get(relative))
    assert.deepEqual(await readRepositoryFile(relative, root), await readFile(path))
    await rm(path); await symlink(join(root, 'other.py'), path); await writeFile(join(root, 'other.py'), sources.get(relative))
    await assert.rejects(readRepositoryFile(relative, root), /APPROVAL_SOURCE_SYMLINK/)
    await assert.rejects(readRepositoryFile('../../outside', root), /APPROVAL_SOURCE_PATH_INVALID/)
  } finally { await rm(root, { recursive: true, force: true }) }
})

test('committed approval manifest matches the actual current source tree', async () => {
  assert.equal((await validateApproval(approval)).image, IMAGE)
})
