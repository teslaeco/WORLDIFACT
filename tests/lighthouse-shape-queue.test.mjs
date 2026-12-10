import test from 'node:test'
import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { copyFile, mkdir, mkdtemp, readFile, readdir, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { promisify } from 'node:util'
import { setTimeout as delay } from 'node:timers/promises'

const execute = promisify(execFile)

test('local study deduplicates submissions and publishes only matching complete evidence', async () => {
  const root = await mkdtemp(join(tmpdir(), 'wf-shape-queue-test-'))
  try {
    const scripts = join(root, 'scripts', 'experiments')
    const inputs = join(root, 'public', 'experiments', 'lighthouse', 'inputs')
    const workspace = join(root, 'workspace')
    await Promise.all([scripts, inputs, workspace].map(dir => mkdir(dir, {recursive: true})))
    const queue = join(scripts, 'shape_study.py')
    await copyFile(new URL('../scripts/experiments/shape_study.py', import.meta.url), queue)
    await writeFile(join(inputs, 'prompt.txt'), 'fixture prompt')
    await writeFile(join(inputs, 'reference.png'), 'fixture image')
    await writeFile(join(scripts, 'shap_e_cpu.py'), `
# Integration fixture for process orchestration. It never imports an ML library.
import argparse, hashlib, json, os, struct, time
from pathlib import Path
args = argparse.ArgumentParser()
for name in ('mode','input','output'): args.add_argument('--'+name)
args = args.parse_args()
state = Path(os.environ['WF_SHAPE_WORKSPACE'])
mutex = state / 'one-at-a-time'
mutex.touch(exist_ok=False)
try:
    with (state / 'invocations').open('a') as log: print(args.mode, file=log)
    while (state / ('hold-' + args.mode)).exists(): time.sleep(0.02)
    time.sleep(0.2)
    result = Path(args.output)
    result.mkdir()
    glb = struct.pack('<4sII', b'glTF', 2, 12)
    texture = bytes.fromhex('89504e470d0a1a0a')
    (result / 'model.glb').write_bytes(glb)
    (result / 'texture.png').write_bytes(texture)
    sha = lambda data: hashlib.sha256(data).hexdigest()
    receipt = {'job_id':os.environ['STUDIO_SHAPE_JOB_ID'], 'mode':args.mode,
               'input_sha256':sha(Path(args.input).read_bytes()), 'glb_sha256':sha(glb), 'texture_sha256':sha(texture)}
    if args.mode == 'image' and not (state / 'fixed').exists(): receipt['input_sha256'] = 'mismatched'
    (result / 'receipt.json').write_text(json.dumps(receipt))
finally:
    mutex.unlink()
`)
    const env = {...process.env, WF_SHAPE_WORKSPACE: workspace}
    const invoke = async (...args) => JSON.parse((await execute('python3', [queue, ...args], {env})).stdout)
    const waitFor = async (mode, state) => {
      const end = Date.now() + 15000
      do {
        const job = (await invoke('status'))[mode]
        if (job.state === state) return job
        await delay(80)
      } while (Date.now() < end)
      throw new Error('Queue did not reach ' + state)
    }
    const linux = process.platform === 'linux'
    const holdText = join(workspace, 'hold-text')
    if (linux) await writeFile(holdText, '')
    const jobs = await Promise.all([invoke('submit', 'text'), invoke('submit', 'text'), invoke('submit', 'image')])
    assert.equal(jobs[0].id, jobs[1].id)
    assert.notEqual(jobs[0].id, jobs[2].id)
    const state = (await readdir(workspace)).find(name => name.startsWith('lighthouse-queue-'))
    if (linux) {
      try {
        const running = await waitFor('text', 'running')
        assert.deepEqual(Object.keys(running).sort(), ['id','mode','state'])
        const path = join(workspace, state, 'text.json')
        const {pid_start, ...legacy} = JSON.parse(await readFile(path, 'utf8'))
        assert.ok(Number.isInteger(pid_start))
        // A replacement process with matching argv still has a different start time.
        await writeFile(path, JSON.stringify({...legacy, pid_start: pid_start + 1}))
        assert.deepEqual((await invoke('status')).text, {...running, state: 'error'})
        // A real worker started by the previous version can continue after a restart.
        await writeFile(path, JSON.stringify(legacy))
        assert.deepEqual((await invoke('status')).text, running)
      } finally { await rm(holdText, {force: true}) }
    }
    const text = await waitFor('text', 'completed')
    assert.equal(text.id, jobs[0].id)
    assert.equal((await invoke('submit', 'text')).id, text.id)
    const image = await waitFor('image', 'error')
    if (linux) {
      // Both PIDs answer kill(0). The unrelated live process even mentions the job ID.
      const observed = await execute('python3', ['-c', `
import json, os, subprocess, sys
from pathlib import Path
queue, path, job_id = sys.argv[1:]
def status_with(pid):
    os.kill(pid, 0)
    Path(path).write_text(json.dumps({'id': job_id, 'mode': 'image', 'state': 'running', 'pid': pid}))
    output = subprocess.check_output([sys.executable, queue, 'status'])
    return json.loads(output)['image']
unrelated = status_with(os.getpid())
child = os.fork()
if child == 0: os._exit(0)
try:
    os.waitid(os.P_PID, child, os.WEXITED | os.WNOWAIT)
    print(json.dumps([unrelated, status_with(child)]))
finally:
    os.waitpid(child, 0)
`, queue, join(workspace, state, 'image.json'), image.id], {env})
      assert.deepEqual(JSON.parse(observed.stdout), [image, image])
    }
    assert.equal((await invoke('submit', 'image')).id, image.id)
    assert.equal((await invoke('submit', 'image', '--id', 'stale-attempt')).id, image.id)
    assert.deepEqual((await readFile(join(workspace, 'invocations'), 'utf8')).trim().split('\n').sort(), ['image','text'])
    const published = join(inputs, '..', 'shap-e')
    await assert.rejects(readFile(join(published, 'image', 'model.glb')), {code: 'ENOENT'})
    await writeFile(join(workspace, 'fixed'), '')
    const retried = await invoke('submit', 'image', '--id', image.id)
    assert.notEqual(retried.id, image.id)
    assert.equal((await waitFor('image', 'completed')).id, retried.id)
    assert.deepEqual(Object.keys(JSON.parse(await readFile(join(published, 'image', 'job.json'), 'utf8'))).sort(),
      ['id','mode','sha256','state'])
    assert.equal(JSON.parse(await readFile(join(published, 'image', 'receipt.json'), 'utf8')).job_id, retried.id)
    assert.deepEqual((await readFile(join(workspace, 'invocations'), 'utf8')).trim().split('\n').sort(), ['image','image','text'])
  } finally { await rm(root, {recursive: true, force: true}) }
})

test('the development action is restricted to fixed-input same-origin loopback requests', async () => {
  const { lighthouseCpuQueue } = await import('../scripts/experiments/lighthouseVite.ts')
  const originalPython = process.env.STUDIO_SHAPE_PYTHON
  const originalWorkspace = process.env.WF_SHAPE_WORKSPACE
  try {
    process.env.STUDIO_SHAPE_PYTHON = 'never-start-a-worker-in-this-test'
    process.env.WF_SHAPE_WORKSPACE = tmpdir()
    let handle
    lighthouseCpuQueue().configureServer({config: {root: '.'}, middlewares: {use: middleware => { handle = middleware }}})
    const request = async (path, headers) => {
      const result = {statusCode: 0, setHeader() {}, end() {}}
      await handle({method: 'POST', url: '/experiments/lighthouse/_local-shape/' + path, headers},
        result, () => assert.fail('Unexpected pass-through'))
      return result.statusCode
    }
    const local = {host: '127.0.0.1:5181', origin: 'http://127.0.0.1:5181', 'x-worldifact-study':'lighthouse'}
    assert.equal(await request('text', {...local, host: 'study.example', origin: 'https://study.example'}), 503)
    assert.equal(await request('image', {...local, origin: 'http://localhost:5182'}), 403)
    assert.equal(await request('text', {...local, 'content-length': '24'}), 400)
    assert.equal(await request('video', local), 404)
  } finally {
    if (originalPython === undefined) delete process.env.STUDIO_SHAPE_PYTHON
    else process.env.STUDIO_SHAPE_PYTHON = originalPython
    if (originalWorkspace === undefined) delete process.env.WF_SHAPE_WORKSPACE
    else process.env.WF_SHAPE_WORKSPACE = originalWorkspace
  }
})
