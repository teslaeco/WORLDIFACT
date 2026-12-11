import assert from 'node:assert/strict'
import test from 'node:test'
import pilot from './pilot.mjs'
import engine from './engine.mjs'

const origin = 'https://studio-test.invalid'
const first = '00000000-0000-4000-8000-000000000001'
const second = '00000000-0000-4000-8000-000000000002'
const scope = 'studio:samples'
const annotations = {
  readOnlyHint: false, destructiveHint: false, idempotentHint: false, openWorldHint: false,
}
const examples = {
  create_model: {shape:'box', width:80, depth:40, height:120},
  create_world: {terrain:'island', seed:42},
  create_game: {terrain:'coast', seed:42},
  create_icon: {shape:'gem', color:'teal'},
}

globalThis.fetch = () => { throw Error('Unexpected network request in the offline test') }

function fixture() {
  const handles = new Map()
  const env = {
    PILOT_SUBJECTS: first + ',' + second,
    MCP_RESOURCE_URL: origin + '/mcp',
    fixtureSession: {user:{id:first}, scopes:[scope]},
    PRIVATE_STORE: {async fetch(url, init) {
      const body = JSON.parse(init.body)
      if (url === 'http://store/limit') return new Response(null, {status:204})
      assert.equal(url, 'http://store/kv')
      const [key, value, options] = body.args
      if (body.op === 'put') {
        handles.set(key, {value:JSON.parse(value), ttl:options.expirationTtl})
        return Response.json(null)
      }
      assert.equal(body.op, 'get')
      assert.equal(value, 'json')
      return Response.json(handles.get(key)?.value ?? null)
    }},
  }
  return {env, handles, serve:request => pilot.fetch(request, env, {})}
}

function rpc(method, params = {}) {
  return new Request(origin + '/mcp', {
    method:'POST', headers:{'content-type':'application/json'},
    body:JSON.stringify({jsonrpc:'2.0', id:1, method, params}),
  })
}

test('wrapper advertises actual handle writes and OAuth on all four tools', async () => {
  const {serve, handles} = fixture()
  const response = await serve(rpc('tools/list'))
  assert.equal(response.status, 200)
  const {result:{tools}} = await response.json()
  assert.deepEqual(tools.map(t => t.name).sort(), Object.keys(examples).sort())
  for (const tool of tools) {
    assert.deepEqual(tool.annotations, annotations)
    assert.deepEqual(tool.securitySchemes, [{type:'oauth2', scopes:[scope]}])
    assert.deepEqual(tool._meta.securitySchemes, tool.securitySchemes)
  }
  assert.equal(handles.size, 0)
})

test('generator retains its original read-only, idempotent catalogue', async () => {
  const response = await engine.fetch(rpc('tools/list'), {PUBLIC_ORIGIN:origin})
  const {result:{tools}} = await response.json()
  assert.equal(tools.length, 4)
  for (const tool of tools) {
    assert.deepEqual(tool.annotations, {...annotations, readOnlyHint:true, idempotentHint:true})
  }
})

test('repeating each valid call creates two distinct owner-bound expiring handles', async () => {
  const {serve, handles, env} = fixture()
  for (const [name, args] of Object.entries(examples)) {
    const links = []
    for (let count = 0; count < 2; count++) {
      const response = await serve(rpc('tools/call', {name, arguments:args}))
      assert.equal(response.status, 200)
      const {result} = await response.json()
      const link = new URL(result.structuredContent.downloadUrl)
      assert.equal(link.origin, origin)
      assert.match(link.pathname, /^\/download\/[0-9a-f-]{36}$/)
      const handle = handles.get('studio-download:' + link.pathname.split('/')[2])
      assert.equal(handle.ttl, 3600)
      assert.equal(handle.value.owner, first)
      assert.equal(new URL(handle.value.path, origin).pathname, '/download/' + name)
      links.push(link.href)
    }
    assert.notEqual(links[0], links[1])
    if (name === 'create_model') {
      const response = await serve(new Request(links[0]))
      assert.equal(response.status, 200)
      assert.equal(Buffer.from(await response.arrayBuffer()).toString('ascii', 0, 4), 'glTF')
      env.fixtureSession = {user:{id:second}, scopes:[scope]}
      assert.equal((await serve(new Request(links[0]))).status, 403)
      env.fixtureSession = {user:{id:first}, scopes:[scope]}
    }
  }
  assert.equal(handles.size, 8)
})

test('anonymous tool call is refused without creating a download handle', async () => {
  const {env, handles, serve} = fixture()
  env.fixtureSession = null
  const response = await serve(rpc('tools/call', {name:'create_icon', arguments:examples.create_icon}))
  assert.equal(response.status, 401)
  assert.ok(response.headers.get('www-authenticate')?.includes(scope))
  assert.equal(handles.size, 0)
})
