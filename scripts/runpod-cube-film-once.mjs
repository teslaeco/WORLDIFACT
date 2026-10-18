/** One owner-authorized, disposable GPU recording of the public Cube Chess demo.
 * The Runpod key stays in GitHub Production. Only an ephemeral SSH public key
 * and public source enter the pod. No Oracle, model endpoint or Astra operation.
 */
import { spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { isIP } from 'node:net'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { setTimeout as delay } from 'node:timers/promises'

export const SOURCE_SHA = 'ad46c61e27ab82a9f6471bee184e8bd4f151e9e5'
export const IMAGE = 'runpod/pytorch:1.0.3-cu1281-torch291-ubuntu2404'
export const MAX_HOURLY_USD = 1
export const MAX_RUNTIME_MS = 20 * 60 * 1000
export const POD_VOLUME_GB = 10
export const MIN_CUDA_VERSION = '13.2'
export const MIN_NVIDIA_DRIVER = '595.45.04'
const PRIOR_RUNS = Object.freeze([
  { runId: '39153473216', commit: 'cd5e288f443e6387d6707b292f9f161bd8c542cc',
    reason: 'POD_CONFIGURATION_REFUSED', elapsedSeconds: 5, resourcesCreated: 1, cleanupVerified: true },
  { runId: '39154499785', commit: 'b447cdd4f558597c1e7814d68521499b2b4a7b8a',
    reason: 'bad_request', elapsedSeconds: 66, resourcesCreated: 0, cleanupVerified: true },
  { runId: '39155790590', commit: '0445f712d3c171537ee51d9adb288b93bac78f5e',
    reason: 'POD_CONFIGURATION_REFUSED', elapsedSeconds: 17, resourcesCreated: 1, cleanupVerified: true },
  { runId: '39156570165', commit: '57016905c76d39396b0a581d6fb865869856cfa5',
    reason: 'GPU_BOOTSTRAP_OR_RECORDING_FAILED', elapsedSeconds: 195, resourcesCreated: 1, cleanupVerified: true },
  { runId: '39157938998', commit: 'bf55b53a5b9df8a1ac462f3cce0efbc8a4728188',
    reason: 'GPU_BOOTSTRAP_OR_RECORDING_FAILED', elapsedSeconds: 216, resourcesCreated: 1, cleanupVerified: true },
  { runId: '39159450204', commit: 'e2b1e291c1c0cd66508bc42436064af6026c24c7',
    reason: 'GPU_BOOTSTRAP_OR_RECORDING_FAILED', elapsedSeconds: 94, resourcesCreated: 1, cleanupVerified: true },
  { runId: '39160338574', commit: 'b91e08109b86997af605ae7735d90c977f31462c',
    reason: 'GPU_BOOTSTRAP_OR_RECORDING_FAILED', elapsedSeconds: 184, resourcesCreated: 1, cleanupVerified: true }
])
const CONTINUATION_RUNTIME_MS = 480 * 1000
export const PURPOSE = 'authentic-cube-start-demo-20261018'
export const OPERATOR_REF = 'refs/heads/ops/cube-film-20261018'
export const GPU_PRIORITY = Object.freeze([
  'NVIDIA GeForce RTX 4090', 'NVIDIA L4', 'NVIDIA RTX A5000',
  'NVIDIA RTX A4000', 'NVIDIA GeForce RTX 3090', 'NVIDIA A40'
])
const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const OUTPUT = join(ROOT, 'cube-film-output')
const STATE = join(OUTPUT, 'execution-receipt.json')
const MARKER = join(ROOT, 'ops/CUBE_FILM_ONCE_20261018.json')
const CONTINUATION = join(ROOT, 'ops/CUBE_FILM_INTRO_20261018.json')
const RUNTIME = join(ROOT, 'tools/cube_film')
const MOVIE = 'Cube_Chess_512_AI_Original_Demo_GPU_1080p.mp4'

export function taskName(runId) {
  if (!/^[1-9][0-9]{5,18}$/.test(String(runId))) throw Error('INVALID_RUN_ID')
  return `cube-film-${runId}`
}

export function selectGpu(gpus) {
  if (!Array.isArray(gpus) || gpus.length > 300) throw Error('GPU_CATALOG_INVALID')
  const stockRank = { HIGH: 3, MEDIUM: 2, LOW: 1 }
  const bestDataCenter = gpu => {
    if (!Array.isArray(gpu.dataCenterAvailability)) return null
    return gpu.dataCenterAvailability.filter(dc => typeof dc.dataCenterId === 'string'
      && dc.dataCenterId.length < 60 && !/\s/.test(dc.dataCenterId)
      && /^[A-Z]{2,4}(?:-[A-Z0-9]{1,12}){1,4}$/.test(dc.dataCenterId)
      && Object.hasOwn(stockRank, String(dc.stockStatus).toUpperCase()))
      .map(dc => ({ dataCenterId: dc.dataCenterId, stockStatus: String(dc.stockStatus).toUpperCase() }))
      .sort((a, b) => stockRank[b.stockStatus] - stockRank[a.stockStatus]
        || a.dataCenterId.localeCompare(b.dataCenterId))[0] ?? null
  }
  const eligible = gpus.filter(g => GPU_PRIORITY.includes(g.gpuId)
    && g.secureCloud === true && g.available === true
    && ['HIGH', 'MEDIUM', 'LOW'].includes(String(g.stockStatus).toUpperCase())
    && typeof g.securePricePerHr === 'number' && Number.isFinite(g.securePricePerHr)
    && g.securePricePerHr > 0 && g.securePricePerHr <= MAX_HOURLY_USD
    && Number.isInteger(g.memoryInGb) && g.memoryInGb >= 16)
    .map(g => ({ ...g, selectedDataCenter: bestDataCenter(g) }))
    .filter(g => g.selectedDataCenter)
  eligible.sort((a, b) => stockRank[b.selectedDataCenter.stockStatus] - stockRank[a.selectedDataCenter.stockStatus]
    || GPU_PRIORITY.indexOf(a.gpuId) - GPU_PRIORITY.indexOf(b.gpuId))
  if (!eligible.length) throw Error('NO_AUTHORIZED_GPU_IN_STOCK_BELOW_PRICE_LIMIT')
  return eligible[0]
}

export function validateOwnedPod(pod, runId) {
  if (!pod || !/^[a-zA-Z0-9_-]{5,80}$/.test(pod.id ?? '')
    || pod.name !== taskName(runId)
    || pod.env?.CUBE_FILM_PURPOSE !== PURPOSE
    || pod.env?.CUBE_FILM_RUN_ID !== String(runId)
    || pod.env?.CUBE_FILM_SOURCE_SHA !== SOURCE_SHA) throw Error('POD_IDENTITY_REFUSED')
  return pod
}

export function validatePodConfiguration(pod) {
  if (pod.imageName !== IMAGE || pod.gpuCount !== 1 || pod.volumeInGb !== POD_VOLUME_GB
    || pod.containerDiskInGb !== 30
    || pod.networkVolumeId || (pod.gpuTypeId !== undefined && pod.gpuTypeId !== ''
      && !GPU_PRIORITY.includes(pod.gpuTypeId))) throw Error('POD_CONFIGURATION_REFUSED')
  return pod
}

export function validateHardwareGpu(stdout, expectedGpu) {
  // REST v2 can omit gpu.id even after startup. Prove the actual assigned
  // hardware through the owned SSH connection before uploading or recording.
  const names = typeof stdout === 'string' ? stdout.trim().split(/\r?\n/).map(s => s.trim()) : []
  if (!GPU_PRIORITY.includes(expectedGpu) || names.length !== 1 || names[0] !== expectedGpu)
    throw Error('HARDWARE_GPU_IDENTITY_REFUSED')
  return names[0]
}

export function validateHardwareDriver(stdout) {
  // A CUDA placement floor selects a compatible host generation; verify the
  // actual driver before preparing the workload rather than trusting placement.
  const version = typeof stdout === 'string' ? stdout.trim() : ''
  if (!/^[0-9]{3,4}\.[0-9]{1,3}\.[0-9]{1,3}$/.test(version))
    throw Error('HARDWARE_DRIVER_VERSION_REFUSED')
  const parts = version.split('.').map(Number)
  const minimum = MIN_NVIDIA_DRIVER.split('.').map(Number)
  for (let i = 0; i < minimum.length; i++) {
    if (parts[i] > minimum[i]) return version
    if (parts[i] < minimum[i]) throw Error('HARDWARE_DRIVER_VERSION_REFUSED')
  }
  return version
}

export function configurationReady(pod) {
  try { validatePodConfiguration(pod); return true } catch {}
  // Provisioning can precede a complete compute snapshot. Never wait through
  // a known wrong allocation; only absent initial fields get time to appear.
  if (pod.runtimeStatus !== 'initializing'
    || (pod.imageName && pod.imageName !== IMAGE)
    || (pod.gpuTypeId !== undefined && pod.gpuTypeId !== '' && !GPU_PRIORITY.includes(pod.gpuTypeId))
    || !Number.isInteger(pod.gpuCount) || pod.gpuCount < 0 || pod.gpuCount > 1
    || !Number.isInteger(pod.volumeInGb) || ![0, POD_VOLUME_GB].includes(pod.volumeInGb)
    || !Number.isInteger(pod.containerDiskInGb) || ![0, 30].includes(pod.containerDiskInGb)
    || pod.networkVolumeId) throw Error('POD_CONFIGURATION_REFUSED')
  return false
}

export function safePodSnapshot(pod) {
  const number = v => typeof v === 'number' && Number.isFinite(v) ? v : null
  return {
    imageProvided: typeof pod.imageName === 'string' && pod.imageName.length > 0,
    imageMatchesExpected: pod.imageName === IMAGE,
    gpuTypeFieldPresent: Object.hasOwn(pod, 'gpuTypeId'), gpuTypeValueType: typeof pod.gpuTypeId,
    gpuType: GPU_PRIORITY.includes(pod.gpuTypeId) ? pod.gpuTypeId : 'unapproved_or_missing',
    gpuCount: number(pod.gpuCount), volumeInGb: number(pod.volumeInGb),
    containerDiskInGb: number(pod.containerDiskInGb),
    networkVolumePresent: Boolean(pod.networkVolumeId),
    runtimeStatus: ['running', 'initializing', 'stopped', 'terminated', 'error'].includes(pod.runtimeStatus)
      ? pod.runtimeStatus : 'unknown',
    costPerHr: number(pod.costPerHr)
  }
}

export function validateRuntimePrice(pod) {
  if (typeof pod.costPerHr !== 'number' || !Number.isFinite(pod.costPerHr)
    || pod.costPerHr <= 0 || pod.costPerHr > MAX_HOURLY_USD) throw Error('ACTUAL_GPU_PRICE_REFUSED')
  return pod.costPerHr
}

export function sshAddress(pod) {
  const ssh = pod.ssh
  if (!ssh || !isIP(ssh.ip) || !Number.isInteger(ssh.port)
    || ssh.port < 1 || ssh.port > 65535) throw Error('SSH_NOT_READY')
  return { ip: ssh.ip, port: ssh.port }
}

export function validateContext(env, cleanup = false) {
  if (env.GITHUB_ACTIONS !== 'true' || env.GITHUB_REPOSITORY !== 'teslaeco/WORLDIFACT'
    || env.GITHUB_REF !== OPERATOR_REF || env.GITHUB_EVENT_NAME !== 'push'
    || (!cleanup && env.GITHUB_RUN_ATTEMPT !== '1')) throw Error('REVIEWED_OPERATOR_CONTEXT_REQUIRED')
  taskName(env.GITHUB_RUN_ID)
  if (!env.RUNPOD_API_KEY) throw Error('RUNPOD_KEY_MISSING')
}

async function command(binary, args, options = {}) {
  const { signal, timeout = 30000, env = process.env, input, allowFailure = false } = options
  signal?.throwIfAborted()
  return new Promise((resolveResult, reject) => {
    const child = spawn(binary, args, { cwd: ROOT, env, signal, stdio: ['pipe', 'pipe', 'pipe'] })
    let stdout = '', stderr = '', oversized = false
    const timer = setTimeout(() => child.kill('SIGKILL'), timeout)
    const receive = (kind, bytes) => {
      if (stdout.length + stderr.length + bytes.length > 8_000_000) { oversized = true; child.kill('SIGKILL'); return }
      if (kind === 'out') stdout += bytes.toString(); else stderr += bytes.toString()
    }
    child.stdout.on('data', b => receive('out', b)); child.stderr.on('data', b => receive('err', b))
    child.once('error', error => { clearTimeout(timer); reject(error) })
    child.once('close', code => {
      clearTimeout(timer)
      if (oversized) return reject(Error('COMMAND_OUTPUT_TOO_LARGE'))
      if (code !== 0 && !allowFailure) {
        const error = Error('COMMAND_FAILED')
        error.stdout = stdout; error.stderr = stderr; error.exitCode = code
        return reject(error)
      }
      resolveResult({ code, stdout, stderr })
    })
    child.stdin.end(input)
  })
}

function cliEnv() {
  // Never inherit unrelated GitHub, Oracle, OpenAI or R2 secrets into CLI children.
  return Object.fromEntries(['PATH', 'HOME', 'LANG', 'TMPDIR', 'RUNPOD_API_KEY']
    .filter(k => process.env[k]).map(k => [k, process.env[k]]))
}

async function cli(args, options = {}) {
  const binary = process.env.CUBE_FILM_RUNPODCTL
  if (!binary || !binary.startsWith('/')) throw Error('PINNED_CLI_PATH_REQUIRED')
  const result = await command(binary, args, { ...options, env: cliEnv(), allowFailure: true })
  if (result.code !== 0) {
    let code = 'RUNPOD_COMMAND_FAILED', status = null, category = 'unspecified'
    for (const line of (result.stderr + '\n' + result.stdout).split('\n')) {
      try {
        const e = JSON.parse(line)
        if (/^[a-z_]{1,60}$/.test(e.code)) code = e.code
        if (Number.isInteger(e.status) && e.status >= 400 && e.status <= 599) status = e.status
        const message = String(e.error ?? e.message ?? '').toLowerCase()
        for (const [kind, pattern] of [
          ['volume_validation', /volume|persistent|mount|disk|storage/],
          ['capacity', /capacity|stock|unavailable|no available|could not find.*gpu|insufficient.*gpu/],
          ['billing', /balance|credit|billing|payment/],
          ['authentication', /unauthorized|forbidden|api.?key|permission/],
          ['image', /image|docker|registry/], ['validation', /validat|invalid|minimum|required|schema/]
        ]) if (pattern.test(message)) { category = kind; break }
      } catch {}
    }
    // Account details and arbitrary provider text stay private; retain technical categories.
    const error = Error(code); error.providerCode = code
    error.providerDiagnostic = { code, status, category }; throw error
  }
  try { return JSON.parse(result.stdout) } catch { throw Error('RUNPOD_RESPONSE_NOT_JSON') }
}

async function writeReceipt(receipt) {
  await mkdir(OUTPUT, { recursive: true })
  await writeFile(STATE, JSON.stringify(receipt, null, 2) + '\n')
}

export async function cleanupOwned(runId, { reconcileAbsent = false, cliCall = cli, wait = delay } = {}) {
  let pods
  // An uncertain create can become visible after its first GET. Reconcile instead
  // of declaring success from one empty list. Never repeat the creation itself.
  for (let attempt = 0; attempt < (reconcileAbsent ? 13 : 1); attempt++) {
    pods = await cliCall(['pod', 'list', '--all', '--name', taskName(runId)])
    if (!Array.isArray(pods) || pods.length > 1) throw Error('CLEANUP_INVENTORY_AMBIGUOUS')
    if (pods.length) break
    if (reconcileAbsent && attempt < 12) await wait(5000)
  }
  if (!pods.length) return { verifiedAbsent: true, resourcesDeleted: 0, reconciledAbsent: reconcileAbsent }
  const pod = validateOwnedPod(await cliCall(['pod', 'get', pods[0].id]), runId)
  try { await cliCall(['pod', 'delete', pod.id], { timeout: 30000 }) }
  catch (error) { if (error.providerCode !== 'not_found' && error.message !== 'RUNPOD_RESPONSE_NOT_JSON') throw error }
  for (let attempt = 0; attempt < 8; attempt++) {
    const remaining = await cliCall(['pod', 'list', '--all', '--name', taskName(runId)])
    if (Array.isArray(remaining) && remaining.length === 0) return { verifiedAbsent: true, resourcesDeleted: 1 }
    await wait(2000)
  }
  throw Error('CLEANUP_NOT_VERIFIED')
}

async function verifyEnvelope() {
  const marker = JSON.parse(await readFile(MARKER, 'utf8'))
  const expected = { revision: PURPOSE, sourceSha: SOURCE_SHA, gpuCount: 1,
    maxHourlyUsd: MAX_HOURLY_USD, maxRuntimeSeconds: MAX_RUNTIME_MS / 1000,
    seconds: 30, width: 1920, height: 1080, fps: 30,
    mode: 'RUN_ONCE', preserveExistingResources: true, newAstraCalls: 0 }
  if (JSON.stringify(marker) !== JSON.stringify(expected)) throw Error('EXECUTION_ENVELOPE_REFUSED')
  const manifest = JSON.parse(await readFile(join(RUNTIME, 'source-sha256.json'), 'utf8'))
  const requiredPaths = ['scripts/runpod-cube-film-once.mjs',
    'tools/cube_film/bootstrap.sh', 'tools/cube_film/prepare_xorg.py',
    'tools/cube_film/xorg.conf.in', 'tools/cube_film/record-original-demo-gpu.mjs',
    'tools/cube_film/install_cli.py']
  if (Object.keys(manifest).sort().join('\n') !== requiredPaths.sort().join('\n')) throw Error('SOURCE_MANIFEST_INCOMPLETE')
  for (const [path, hash] of Object.entries(manifest)) {
    if (!/^(scripts\/runpod-cube-film-once\.mjs|tools\/cube_film\/[a-zA-Z0-9._-]+)$/.test(path)
      || !/^[0-9a-f]{64}$/.test(hash)) throw Error('SOURCE_MANIFEST_REFUSED')
    if (createHash('sha256').update(await readFile(join(ROOT, path))).digest('hex') !== hash)
      throw Error('REVIEWED_SOURCE_HASH_MISMATCH')
  }
}

async function verifyContinuation() {
  const continuation = JSON.parse(await readFile(CONTINUATION, 'utf8'))
  const expected = { revision: PURPOSE, previousRuns: PRIOR_RUNS,
    sourceSha: SOURCE_SHA, gpuCount: 1, maxHourlyUsd: MAX_HOURLY_USD,
    maxRuntimeSeconds: CONTINUATION_RUNTIME_MS / 1000, podLocalVolumeGb: POD_VOLUME_GB,
    requireDataCenterStock: true, requireSshHardwareProof: true,
    minCudaVersion: MIN_CUDA_VERSION, minimumNvidiaDriver: MIN_NVIDIA_DRIVER,
    mode: 'CONTINUE_SAME_FILM_WITH_RENDERED_INTRO' }
  if (JSON.stringify(continuation) !== JSON.stringify(expected)) throw Error('CONTINUATION_ENVELOPE_REFUSED')
}

async function recordOnce(continuation = false) {
  validateContext(process.env)
  await verifyEnvelope()
  if (continuation) await verifyContinuation()
  const runtimeMs = continuation ? CONTINUATION_RUNTIME_MS : MAX_RUNTIME_MS
  const runId = process.env.GITHUB_RUN_ID
  const receipt = { revision: PURPOSE, sourceSha: SOURCE_SHA, status: 'PREFLIGHT',
    gpuCreateCalls: 0, gpuCount: 1, maxHourlyUsd: MAX_HOURLY_USD,
    minCudaVersion: MIN_CUDA_VERSION, minimumNvidiaDriver: MIN_NVIDIA_DRIVER,
    deadlineSeconds: runtimeMs / 1000, paidAstraCalls: 0, unrelatedResourcesModified: false }
  if (continuation) receipt.continuationOf = PRIOR_RUNS
  await writeReceipt(receipt)
  const controller = new AbortController()
  const onSignal = () => controller.abort(Error('FILM_INTERRUPTED'))
  process.once('SIGTERM', onSignal); process.once('SIGINT', onSignal)
  let scratch, creationAttempted = false, createdId, host
  let failure
  const started = Date.now()
  const watchdog = setTimeout(() => controller.abort(Error('FILM_DEADLINE_REACHED')), runtimeMs)
  const { signal } = controller
  try {
    const before = await cli(['pod', 'list', '--all'], { signal })
    if (!Array.isArray(before)) throw Error('POD_INVENTORY_INVALID')
    if (before.some(p => p.name === taskName(runId))) throw Error('TASK_ALREADY_HAS_A_POD_NO_RETRY')
    if (continuation && before.some(p => PRIOR_RUNS.some(prior => p.name === taskName(prior.runId))))
      throw Error('PREVIOUS_TASK_POD_STILL_PRESENT')
    receipt.existingPodCount = before.length
    const selected = selectGpu(await cli(['gpu', 'list', '--include-unavailable'], { signal }))
    receipt.selectedGpu = selected.gpuId; receipt.catalogUsdPerHour = selected.securePricePerHr
    receipt.selectedDataCenter = selected.selectedDataCenter
    receipt.catalogObservedAt = new Date().toISOString()
    console.log(JSON.stringify({ status: 'GPU_SELECTED', gpu: selected.gpuId,
      hourlyUsd: selected.securePricePerHr, dataCenter: selected.selectedDataCenter,
      maxMinutes: runtimeMs / 60000 }))
    scratch = await mkdtemp(join(tmpdir(), 'cube-film-'))
    const key = join(scratch, 'film-key')
    const bareEnv = { PATH: process.env.PATH, HOME: process.env.HOME, LANG: 'C.UTF-8' }
    await command('ssh-keygen', ['-q', '-t', 'ed25519', '-N', '', '-C', 'cube-film-ephemeral', '-f', key], { env: bareEnv, signal })
    const publicKey = (await readFile(key + '.pub', 'utf8')).trim()
    const podEnv = { PUBLIC_KEY: publicKey, NVIDIA_DRIVER_CAPABILITIES: 'all',
      CUBE_FILM_PURPOSE: PURPOSE, CUBE_FILM_RUN_ID: runId, CUBE_FILM_SOURCE_SHA: SOURCE_SHA }
    // Exactly one creation call. Never retry an uncertain create response.
    receipt.status = 'CREATING'; receipt.gpuCreateCalls = 1
    await writeReceipt(receipt)
    creationAttempted = true
    const created = await cli(['pod', 'create', '--name', taskName(runId), '--image', IMAGE,
      '--gpu-id', selected.gpuId, '--gpu-count', '1', '--cloud-type', 'SECURE',
      '--data-center-ids', selected.selectedDataCenter.dataCenterId,
      '--min-cuda-version', MIN_CUDA_VERSION,
      '--container-disk-in-gb', '30', '--volume-in-gb', String(POD_VOLUME_GB), '--ports', '22/tcp',
      '--volume-mount-path', '/workspace',
      '--env', JSON.stringify(podEnv)], { signal, timeout: 90000 })
    if (!/^[a-zA-Z0-9_-]{5,80}$/.test(created?.id ?? '')) throw Error('CREATE_RESPONSE_MISSING_ID')
    const id = created.id
    createdId = id
    console.log('GPU_CREATED_AWAITING_GRAPHICS_RUNTIME')
    const readyDeadline = Math.min(started + runtimeMs - 5 * 60000, Date.now() + 8 * 60000)
    let pod
    let lastSnapshot
    for (;;) {
      signal.throwIfAborted()
      pod = validateOwnedPod(await cli(['pod', 'get', id], { signal }), runId)
      const snapshot = safePodSnapshot(pod)
      receipt.podConfiguration = snapshot
      if (JSON.stringify(snapshot) !== lastSnapshot) {
        console.log(JSON.stringify({ status: 'POD_CONFIG_SNAPSHOT', ...snapshot }))
        lastSnapshot = JSON.stringify(snapshot)
        await writeReceipt(receipt)
      }
      const complete = configurationReady(pod)
      if (pod.costPerHr !== 0 || pod.runtimeStatus !== 'initializing')
        receipt.actualUsdPerHour = validateRuntimePrice(pod)
      if (['error', 'stopped', 'terminated'].includes(pod.runtimeStatus)) throw Error('POD_RUNTIME_FAILED')
      try { host = sshAddress(pod) } catch { host = null }
      if (complete && host) {
        receipt.actualUsdPerHour = validateRuntimePrice(pod)
        const probe = await command('ssh', ['-i', key, '-p', String(host.port),
          '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'ConnectTimeout=8',
          '-o', 'StrictHostKeyChecking=accept-new', '-o', `UserKnownHostsFile=${join(scratch, 'known_hosts')}`,
          `root@${host.ip}`, 'true'], { signal, env: bareEnv, timeout: 10000, allowFailure: true })
        if (probe.code === 0) break
      }
      if (Date.now() >= readyDeadline) throw Error('POD_SSH_READY_TIMEOUT')
      await delay(5000, null, { signal })
    }
    receipt.status = 'RECORDING'; await writeReceipt(receipt)
    console.log('GPU_SSH_CONNECTED_PREPARING_ORIGINAL_DEMO')
    const connection = ['-i', key, '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes',
      '-o', 'StrictHostKeyChecking=yes', '-o', `UserKnownHostsFile=${join(scratch, 'known_hosts')}`,
      '-o', 'ConnectTimeout=15']
    const ssh = [...connection, '-p', String(host.port), `root@${host.ip}`]
    const remote = isIP(host.ip) === 6 ? `[${host.ip}]` : host.ip
    const hardware = await command('ssh', [...ssh, 'nvidia-smi --query-gpu=name --format=csv,noheader'],
      { signal, env: bareEnv, timeout: 15000 })
    receipt.hardwareGpu = validateHardwareGpu(hardware.stdout, selected.gpuId)
    const driver = await command('ssh', [...ssh, 'nvidia-smi --query-gpu=driver_version --format=csv,noheader'],
      { signal, env: bareEnv, timeout: 15000 })
    receipt.hardwareDriverVersion = validateHardwareDriver(driver.stdout)
    receipt.hardwareIdentityVerified = true
    console.log(JSON.stringify({ status: 'ASSIGNED_HARDWARE_VERIFIED', gpu: receipt.hardwareGpu,
      driver: receipt.hardwareDriverVersion }))
    await writeReceipt(receipt)
    await command('ssh', [...ssh, 'mkdir -p /workspace/cube-film/runtime'], { signal, env: bareEnv })
    await command('scp', [...connection, '-P', String(host.port), '-r', RUNTIME + '/.',
      `root@${remote}:/workspace/cube-film/runtime/`], { signal, env: bareEnv, timeout: 90000 })
    const remaining = Math.max(60, Math.floor((started + runtimeMs - Date.now() - 90000) / 1000))
    let renderError
    try {
      const result = await command('ssh', [...ssh,
        `timeout --signal=TERM --kill-after=15s ${remaining}s env CUBE_FILM_DISPOSABLE_POD=1 bash /workspace/cube-film/runtime/bootstrap.sh`],
      { signal, env: bareEnv, timeout: remaining * 1000 + 25000 })
      console.log(result.stdout.split('\n').filter(line => line.startsWith('CUBE_FILM_')).join('\n'))
    } catch (error) { renderError = error }
    // Save output before destroying this disposable container, also after a failed recorder.
    await mkdir(join(OUTPUT, 'recordings'), { recursive: true })
    const copied = await command('scp', [...connection, '-P', String(host.port), '-r',
      `root@${remote}:/workspace/cube-film/recordings/.`, join(OUTPUT, 'recordings/')],
    { env: bareEnv, timeout: 90000, allowFailure: true })
    if (renderError) throw Error('GPU_BOOTSTRAP_OR_RECORDING_FAILED')
    if (copied.code !== 0) throw Error('RECORDING_DOWNLOAD_FAILED')
    const moviePath = join(OUTPUT, 'recordings', MOVIE)
    const movieBytes = await readFile(moviePath)
    if (movieBytes.length < 500000) throw Error('MOVIE_TOO_SMALL')
    const probe = JSON.parse((await command('ffprobe', ['-v', 'error', '-show_streams', '-show_format',
      '-of', 'json', moviePath], { env: bareEnv })).stdout)
    const video = probe.streams?.find(s => s.codec_type === 'video')
    if (!video || video.width !== 1920 || video.height !== 1080 || video.codec_name !== 'h264'
      || Number(probe.format?.duration) < 29.5 || Number(probe.format?.duration) > 31)
      throw Error('FINAL_VIDEO_FORMAT_REFUSED')
    receipt.video = { filename: MOVIE, bytes: movieBytes.length,
      sha256: createHash('sha256').update(movieBytes).digest('hex'),
      width: video.width, height: video.height, duration: Number(probe.format.duration), fps: video.avg_frame_rate }
    receipt.status = 'FILM_RECORDED'
  } catch (error) {
    failure = error
    receipt.status = 'FAILED'
    receipt.reason = /^[A-Z_a-z0-9]{1,100}$/.test(error.message) ? error.message : 'FILM_EXECUTION_FAILED'
    if (error.providerDiagnostic) receipt.providerError = error.providerDiagnostic
  } finally {
    clearTimeout(watchdog)
    if (creationAttempted) {
      try { receipt.cleanup = await cleanupOwned(runId, { reconcileAbsent: !createdId }) }
      catch { receipt.cleanup = { verifiedAbsent: false, reason: 'INDEPENDENT_CLEANUP_REQUIRED' }; failure ??= Error('CLEANUP_REQUIRED') }
    } else receipt.cleanup = { verifiedAbsent: true, resourcesDeleted: 0, noCreateAttempted: true }
    receipt.elapsedSeconds = Math.round((Date.now() - started) / 1000)
    if (receipt.actualUsdPerHour) receipt.modeledGpuCostUsd = Number((receipt.elapsedSeconds / 3600 * receipt.actualUsdPerHour).toFixed(4))
    receipt.costIsInvoice = false
    await writeReceipt(receipt)
    if (scratch) await rm(scratch, { recursive: true, force: true })
    process.removeListener('SIGTERM', onSignal); process.removeListener('SIGINT', onSignal)
  }
  console.log(JSON.stringify(receipt))
  if (failure) process.exitCode = 1
}

async function main() {
  const mode = process.argv[2]
  if (mode === '--cleanup') {
    validateContext(process.env, true)
    const result = await cleanupOwned(process.env.GITHUB_RUN_ID, { reconcileAbsent: true })
    await mkdir(OUTPUT, { recursive: true })
    await writeFile(join(OUTPUT, 'independent-cleanup.json'), JSON.stringify(result, null, 2) + '\n')
    console.log(JSON.stringify({ status: 'INDEPENDENT_CLEANUP', ...result }))
  } else if (mode === '--run') await recordOnce()
  else if (mode === '--continue') await recordOnce(true)
  else if (mode === '--verify-continuation') { await verifyContinuation(); console.log('CUBE_FILM_CONTINUATION_ENVELOPE_OK') }
  else if (mode === '--verify-envelope') { await verifyEnvelope(); console.log('CUBE_FILM_REVIEWED_SOURCE_OK') }
  else throw Error('EXPLICIT_RUN_OR_CLEANUP_MODE_REQUIRED')
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch(error => { console.error(/^[A-Z_a-z0-9]{1,100}$/.test(error.message) ? error.message : 'CUBE_FILM_OPERATOR_FAILED'); process.exitCode = 1 })
}
