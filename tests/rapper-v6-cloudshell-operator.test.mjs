import test from 'node:test'
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import {readFileSync} from 'node:fs'
import {fileURLToPath} from 'node:url'

const program=fileURLToPath(new URL('../tools/rapper_v6/cloudshell_prepare_once.py',import.meta.url))
const source=readFileSync(program,'utf8')

test('operator program and embedded Oracle VM instructions parse correctly without provider access',()=>{
  const parsed=spawnSync('python3',['-B','-c',
    'import ast,runpy,sys; p=sys.argv[1]; ast.parse(open(p).read()); m=runpy.run_path(p); ast.parse(m["REMOTE"]); print("PYTHON_AND_EMBEDDED_VM_SYNTAX_OK")',program],
    {encoding:'utf8',timeout:12000,env:{...process.env,PYTHONDONTWRITEBYTECODE:'1'}})
  assert.equal(parsed.status,0,parsed.stderr||parsed.error?.message||'Syntax invalid')
  assert.match(parsed.stdout,/PYTHON_AND_EMBEDDED_VM_SYNTAX_OK/)
})

test('one-command preparation documents distinct real 8K texture targets and never claims charged GPU',()=>{
  for(const word of ['rapper_v6_geometry_uv.glb','baseColor','normal','metallicRoughness',
    'textureResolution','8192','runpodNetworkVolumeVerified','gpuStarted','False',
    'StrictHostKeyChecking=yes','OWNER_OUTPUT_DIRECTORY_NOT_PRIVATE'])
    assert.ok(source.includes(word),'missing safe contract '+word)
  assert.ok(!source.includes('os.environ["RUNPOD_API_KEY"]'))
  assert.ok(!source.includes('POST /v2/'))
})
