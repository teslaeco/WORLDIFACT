export default {
  async test(_controller, env) {
    const rpc = (method, params) => env.STUDIO.fetch('https://studio-test.invalid/mcp', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({jsonrpc:'2.0', id:1, method, params}),
    })
    const response = await rpc('tools/list', {})
    if (response.status !== 200) throw Error('tools/list status ' + response.status)
    const {result:{tools}} = await response.json()
    const expected = ['create_game', 'create_icon', 'create_model', 'create_world']
    if (tools.map(tool => tool.name).sort().join() !== expected.join()) throw Error('Tool inventory')
    for (const tool of tools) {
      for (const hint of ['readOnlyHint','destructiveHint','idempotentHint','openWorldHint']) {
        if (tool.annotations[hint] !== false) throw Error('Wrong hint ' + tool.name + '/' + hint)
      }
      for (const schemes of [tool.securitySchemes, tool._meta.securitySchemes]) {
        if (schemes.length !== 1 || schemes[0].type !== 'oauth2' ||
            schemes[0].scopes.join() !== 'studio:samples') throw Error('Wrong OAuth declaration')
      }
    }
    const anonymous = await rpc('tools/call', {name:'create_icon', arguments:{shape:'gem',color:'teal'}})
    if (anonymous.status !== 401 || !anonymous.headers.get('WWW-Authenticate')?.includes('studio:samples')) {
      throw Error('Anonymous call did not return Studio challenge')
    }
  },
}
