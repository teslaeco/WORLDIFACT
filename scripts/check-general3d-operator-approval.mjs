/** Pre-secret, offline source approval for one owner-only bounded pilot.
 * The separate exact-head CI guard must also pass. This does not start a job,
 * alter remote vars, or claim that the derived image already generated a model.
 */
import { createHash } from 'node:crypto'
import { constants } from 'node:fs'
import { appendFile, open, realpath } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
export const MANIFEST = 'ops/GENERAL3D_OPERATOR_APPROVAL_20261021.json'
export const IMAGE = 'ghcr.io/teslaeco/worldifact-runpod3d@sha256:71ef1ee205d5ca4704650a73b6a463323d20b261dd578e15170a93fc9a991299'
export const OWNER = '55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'
const BASE_IMAGE = 'ghcr.io/teslaeco/worldifact-runpod3d@sha256:cba3ac8b5cd53f12cbfa0dc76cb25e35584c26c1595e78ca62ec1c575dd046fc'
const LICENSE_SHA256 = '7d94dfa5b931046dc24302dbe79a2fd8b6d6f7bef8b09142f073657057ced658'
export const IMAGE_SOURCE_GIT_BLOBS = {
  'tools/general3d/split_assets.py': 'c7e8263ae186983a1a2d576af9943fb9c2be1040',
  'tools/runpod_runtime/Dockerfile.general3d': 'ef60a90fde5c287498dd6c75d77e4e51b96049e2',
  'tools/runpod_runtime/Dockerfile.general3d.dockerignore': '7ab5e2415035e305a293816ea8894e3f5699cb42',
  'tools/runpod_worker/contracts.py': 'e7c7a20191bd2b6d7b737be6ce58c1fbb9650695',
  'tools/runpod_worker/engine.py': 'b2bb478653f542c2a85c6c78d2638c53697f7259',
  'tools/runpod_worker/handler.py': '7cdc6681e116dcd4d6a950d723e0159268fac14e',
  'tools/runpod_worker/blender_export.py': '1ba0191bfce719797eca07a4f5982bae5b189daf',
  'tools/runpod_runtime/Dockerfile': '355d1e68af611c215b499dab0c28028a2737fcec',
  'tools/runpod_runtime/download_bundle.py': '6d6898ab91bebe28b47ccf56b24b3d7eaa7cd178',
  'tools/runpod_runtime/inspect_runtime.py': 'c2aa2f01c6e90bc0462de82301ca7e2eb7e7f192',
  'tools/runpod_runtime/license-review.json': 'e4532dcb4198a14356d557d6982bf34aa5f51bd4',
  'tools/runpod_runtime/requirements.txt': 'b0fd2d3470980f161ea6c34c3f00602434a34bf5',
  'tools/runpod_worker/requirements.txt': '5a3d7a47e021fc21e7d3870321260b440ba477f7',
  'tools/runpod_worker/storage.py': '78e3424c545a40293463c6c130e92623495a81d7',
  'tools/runpod_worker/trellis_mit_patch.py': '64da676aeb5a2ed83f6071772d603af511ac082c',
  'tools/runpod_worker/worldifact_drtk_uv.py': '0c1b5a8ae9124bb1bdf97c6312a1337a31b5601d',
  'tools/runpod_worker/uv_contract.py': 'e2ce6ec87cbf0ca518a46689ab77cdfc1c56ecce',
}
export const DISPATCH_SOURCE_PATHS = [
  'tools/general3d/runpod_once.py', 'tools/general3d/operator_budget.py',
  'tools/general3d/prepare_owner_existing_r2.py', 'tools/general3d/prepare_private.py',
  'scripts/reserve-operator-budget-preview.mjs', 'tools/operator_budget_bridge/worker.mjs',
  'scripts/read-owner-account-preview.mjs', 'tools/owner_account_read/worker.mjs',
  'server/operatorRunBudget.ts', 'server/adminEntitlement.ts', 'tools/runpod_owner_v3/execute.py',
  'scripts/require-reviewed-ci-head.mjs', 'scripts/check-general3d-operator-approval.mjs',
]
// Revalidated small GitHub receipt archives; no private account/source data is
// copied here. The CPU build and historical GPU execution remain distinct.
export const EVIDENCE = {
  imageBuild: { runId: '39378751211', sourceCommit: '511f080f5b89dc1bcd01e3f72541a7a4ce8a658f',
    artifactId: '12244359814', archiveSha256: '2ce611c872e14142b7cf533bfea2b8977218254b5b5281ad745ae81fb30afccf',
    receiptSha256: '299f1f2dd7d262202950a6993fdc8fae999d5bc884a04741e0f397e726ed0473',
    image: IMAGE, baseImage: BASE_IMAGE, private: true, gpuLaunched: false, paidProviderCalls: 0 },
  nativeImage: { runId: '39062301812', sourceCommit: '18c535b8dc44e77982a7f1e48c9b8e1187305f10',
    artifactId: '12112181602', archiveSha256: '0cc8aa3d01e5d12bf0887be8f557b8e49c5c2706c7a4f62746803bdbf98bf7ce',
    image: BASE_IMAGE, receiptSha256: '9f5b313b0e0f7e25fe015e36cb71f2424fb18cf309a60ae96426d0608f49c8c7',
    runtimeReceiptSha256: '422b1503138176c090183a4772e3de0345a6789f48fa0da20aa2866d2efa94cb',
    weightBundleManifestSha256: 'a44f8ee4d4720d769b6235d7cf4aff148dc985fbae7b317f1484549952e3a021',
    licenseReviewSha256: LICENSE_SHA256, unchangedNativeDependenciesAndWeights: true },
  nativeExecution: { runId: '39069183817', sourceCommit: 'ba7ea6f434fadc1cee8a3ae22c6e1c09b8ad803e',
    artifactId: '12114599600', archiveSha256: 'db63ab1590d9db9c434f6f5b8406f241ced164af1ddf7e3fe7644b48cf6fed36',
    receiptSha256: '6ee4295be1ede08350404ddd9695679db1799c069daa55706868af1f4f98db7e',
    image: BASE_IMAGE, providerStatus: 'COMPLETED', inferenceAttempts: 1, gpuName: 'NVIDIA H100 80GB HBM3',
    computeCapability: [9, 0], evidenceSource: 'CUDA_RUNTIME_QUERY', kernelPreflight: 'PASS',
    cleanupArtifactId: '12114433207', cleanupArchiveSha256: '628d549055a38b083dc86540e40e2ba5062d483af254533d9856bc5c22c9b830',
    cleanupReceiptSha256: '8a8031c84a89b2d43345d129c1df26b7c93e8c25339d37ea673ce3350dd3203f', endpointDeleted: true },
  qualification: { nativeSm90: 'inherited-qualified', exactGenericInference: 'unverified-first-authorized-pilot',
    licenses: 'reuse-unchanged-direct-dependency-review', privateImageOnly: true, freshGpuQualificationClaimed: false,
    globalGenerationEnabled: false, customerBillingPathVerified: false },
}
export const LIMITS = { runId: 'worldifact-overnight-2026-10-21', approvalId: '7dd1bdeb-c322-44dd-8b38-f8d6b1a7d082',
  pointsCap: 1200, providerCapCents: 2000, gpuCapCents: 600, maximumNewPilotJobs: 1,
  durableReservationRequired: true, liveFreshAccountCheckRequired: true, automaticPaidRetryAllowed: false }
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value)
const exact = (value, keys) => object(value) && Object.keys(value).length === keys.length && Object.keys(value).every(key => keys.includes(key))
const canonical = value => JSON.stringify(ordered(value))
function ordered(value) { return Array.isArray(value) ? value.map(ordered) : object(value) ? Object.fromEntries(Object.keys(value).sort().map(key => [key, ordered(value[key])])) : value }
const fail = code => { throw new Error(code) }
const sha256 = value => createHash('sha256').update(value).digest('hex')
export const gitBlob = bytes => createHash('sha1').update('blob ' + bytes.length + '\0').update(bytes).digest('hex')

export async function readRepositoryFile(path, root = ROOT) {
  if (![MANIFEST, ...DISPATCH_SOURCE_PATHS, ...Object.keys(IMAGE_SOURCE_GIT_BLOBS)].includes(path)) fail('APPROVAL_SOURCE_PATH_INVALID')
  const absolute = resolve(root, path)
  if (await realpath(absolute) !== absolute) fail('APPROVAL_SOURCE_SYMLINK')
  const file = await open(absolute, constants.O_RDONLY | constants.O_NOFOLLOW)
  try {
    const stat = await file.stat()
    if (!stat.isFile() || stat.nlink !== 1 || stat.size < 1 || stat.size > 2097152 || path === MANIFEST && stat.size > 65536) fail('APPROVAL_SOURCE_INVALID')
    const bytes = await file.readFile(); if (bytes.length !== stat.size) fail('APPROVAL_SOURCE_CHANGED')
    return bytes
  } finally { await file.close() }
}

export async function validateApproval(value, { readSource = readRepositoryFile } = {}) {
  if (!exact(value, ['schemaVersion', 'id', 'repository', 'ownerScopeSha256', 'decision', 'reviewRequirements', 'limits', 'evidence', 'imageSourceGitBlobs', 'dispatchSourceGitBlobs']) ||
      value.schemaVersion !== 1 || value.id !== 'general3d-owner-pilot-20261021-v1' || value.repository !== 'teslaeco/WORLDIFACT' || value.ownerScopeSha256 !== OWNER ||
      canonical(value.reviewRequirements) !== canonical(['exact-head-successful-CI', 'root-source-review', 'owner-authorized-merge']) ||
      canonical(value.limits) !== canonical(LIMITS) || canonical(value.evidence) !== canonical(EVIDENCE) ||
      canonical(value.imageSourceGitBlobs) !== canonical(IMAGE_SOURCE_GIT_BLOBS) || !exact(value.dispatchSourceGitBlobs, DISPATCH_SOURCE_PATHS) ||
      !Object.values(value.dispatchSourceGitBlobs).every(hash => /^[a-f0-9]{40}$/.test(hash) && !/^0+$/.test(hash))) fail('APPROVAL_MANIFEST_INVALID')
  if (value.decision !== 'GO_OWNER_ONLY_FIRST_PILOT') fail('APPROVAL_NO_GO')
  for (const [path, expected] of Object.entries({ ...IMAGE_SOURCE_GIT_BLOBS, ...value.dispatchSourceGitBlobs })) {
    if (gitBlob(await readSource(path)) !== expected) fail('APPROVAL_SOURCE_BYTES_CHANGED')
  }
  const licenseBytes = await readSource('tools/runpod_runtime/license-review.json')
  if (sha256(licenseBytes) !== LICENSE_SHA256 || JSON.parse(licenseBytes.toString()).reviewed !== true) fail('APPROVAL_LICENSE_REVIEW_CHANGED')
  return { image: IMAGE, licenses: 'true', sm90: 'true', dispatch_script_sha: value.dispatchSourceGitBlobs['tools/general3d/runpod_once.py'] }
}

export async function main(env = process.env, { readSource = readRepositoryFile,
  writeOutputs = value => appendFile(env.GITHUB_OUTPUT, value, { encoding: 'utf8' }),
  output = value => process.stdout.write(JSON.stringify(value) + '\n') } = {}) {
  try {
    if (env.GITHUB_REPOSITORY !== 'teslaeco/WORLDIFACT' || env.GITHUB_REF !== 'refs/heads/main' || env.GITHUB_EVENT_NAME !== 'workflow_dispatch' || env.GITHUB_RUN_ATTEMPT !== '1' ||
        !/^[a-f0-9]{40}$/.test(env.GITHUB_SHA ?? '') || /^0+$/.test(env.GITHUB_SHA) || env.REVIEWED_SHA !== env.GITHUB_SHA ||
        env.GENERAL3D_CONFIRMATION !== 'ONE-GENERAL3D-H100-MAX-6USD' || env.GENERAL3D_SCOPE !== OWNER ||
        !/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(env.GENERAL3D_JOB_ID ?? '')) fail('APPROVAL_CONTEXT_INVALID')
    const bytes = await readSource(MANIFEST), value = JSON.parse(bytes.toString()), result = await validateApproval(value, { readSource })
    await writeOutputs(Object.entries({ ...result, approval_manifest_sha256: sha256(bytes) }).map(([key, entry]) => key + '=' + entry + '\n').join(''))
    output({ verified: true, decision: 'GO_OWNER_ONLY_FIRST_PILOT', genericInferenceVerified: false }); return 0
  } catch (error) {
    output({ verified: false, decision: 'NO_GO', code: /^APPROVAL_[A-Z_]+$/.test(error?.message ?? '') ? error.message : 'APPROVAL_UNAVAILABLE' }); return 1
  }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().then(code => { process.exitCode = code }).catch(() => { process.stdout.write('{"verified":false,"decision":"NO_GO","code":"APPROVAL_UNAVAILABLE"}\n'); process.exitCode = 1 })
}
