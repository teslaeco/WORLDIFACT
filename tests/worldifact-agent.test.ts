import test from 'node:test'
import assert from 'node:assert/strict'
import { worldifactAgentApi, PLAN_TOOL } from '../server/worldifactAgent.ts'
import { handle } from '../server/worker.ts'

const owner='worldifact-owner-'.padEnd(48,'x')
const id='12345678-1234-4234-8234-123456789abc'
const endpoint='https://worldifact.test/api/agent/plan'
const payload=(mode:'demo'|'live'='live', extras:Record<string,unknown>={})=>
  ({operationId:id,prompt:'Reconstruct a high-quality sandstone rapper from four reference views; prepare detached PBR and printable candidate.',
    portal:'ai-game-lab',mode,...extras})
function request(mode:'demo'|'live'='live', extras:Record<string,unknown>={}, token=owner, origin='https://worldifact.test') {
  return new Request(endpoint,{method:'POST',headers:{Origin:origin,'X-WORLDIFACT-Owner':token,
    'Content-Type':'application/json'},body:JSON.stringify(payload(mode,extras))})
}
const completePlan={
  title:'Sandstone rapper',subjectType:'character',geometryApproach:'Four-view native GPU reconstruction',
  qualityTarget:'QUALITY',suggestedGpu:'A100',
  gameWork:['Export clean GLB geometry and separate FBX'],
  pbrWork:['Bake native resolution baseColor, normal, roughness, metallic, AO'],
  makeChecks:['Check 200 mm height and min walls', 'Validate watertight mesh at supplier'],
  steps:['Audit references','Generate four-view candidate','Perform side and back QA','Validate MAKE'],
  risks:['Unseen parts remain uncertain'],
}
const completed={id:'resp_testing_1234',status:'completed',model:'gpt-6.3-astra',usage:{input_tokens:800,output_tokens:1300},
  output:[{type:'function_call',name:PLAN_TOOL.name,call_id:'call_01',
    arguments:JSON.stringify(completePlan)}]}
function env() {
  const reserved=new Set<string>()
  const events:string[]=[]
  const scope={
    idFromName:(x:string)=>{assert.equal(x,'worldifact-generation-budget-v1');return x},
    get:()=>({fetch:async(r:Request)=>{
      events.push('reserve')
      const data=await r.json() as {id:string}
      assert.equal(new URL(r.url).pathname,'/reserve-studio')
      if(reserved.has(data.id))return Response.json({allowed:false,repeated:true},{status:409})
      reserved.add(data.id)
      return Response.json({allowed:true,repeated:false})
    }}),
  }
  return { env:{
    OWNER_ACCESS_TOKEN:owner, OPENAI_API_KEY:'test-secret-123456',
    OPENAI_MODEL:'gpt-6.3-astra', WORLDIFACT_AGENT_PAID:'true',
    ENABLE_PAID_GENERATION:'true', WORLDIFACT_AGENT_PRICE_REVIEW_UNTIL:'2027-01-01T00:00:00Z',
    GENERATION_REQUEST_LIMIT:'15', GENERATION_EXPIRES_AT:'2027-01-01T00:00:00Z',
    GENERATION_BUDGET:scope,
    GENERATION_LIMITER:{limit:async()=>({success:true})},
  },events}
}
test('owner DEMO plan is local, labels artifacts honestly and makes zero paid calls',async()=>{
  const r=await worldifactAgentApi(request('demo'),{} as never,
    (async()=>{throw Error('No external calls')}) as typeof fetch)
  assert.equal(r?.status,401) // owner auth is mandatory, even for DEMO
  const ready=env()
  const done=await worldifactAgentApi(request('demo'),ready.env as never,
    (async()=>{throw Error('No external calls')}) as typeof fetch)
  assert.equal(done?.status,200)
  const result=await done!.json() as Record<string,any>
  assert.equal(result.provenance.plan,'MOCK')
  assert.equal(result.game.actualModel,false)
  assert.equal(result.make.manufacturingReady,false)
  assert.equal(result.execution.gpuStarted,false)
  assert.deepEqual(ready.events,[])
})
test('owner-only, same origin, method and allowlist checks happen before paid calls',async()=>{
  const {env:e}=env()
  const noFetch=(async()=>{throw Error('Paid call forbidden')}) as typeof fetch
  assert.equal((await worldifactAgentApi(request('live',{},'bad'),e as never,noFetch))?.status,401)
  assert.equal((await worldifactAgentApi(request('live',{},owner,'https://evil.test'),e as never,noFetch))?.status,403)
  assert.equal((await worldifactAgentApi(request('live',{extra:true}),e as never,noFetch))?.status,400)
  assert.equal((await worldifactAgentApi(request('live',{operationId:'wrong'}),e as never,noFetch))?.status,400)
  assert.equal((await worldifactAgentApi(request('live',{portal:'evil'}),e as never,noFetch))?.status,400)
  assert.equal((await worldifactAgentApi(new Request(endpoint,{method:'GET'}),e as never,noFetch))?.status,401)
  assert.equal(await worldifactAgentApi(new Request('https://worldifact.test/api/unknown'),e as never,noFetch),null)
})
test('paid execution counts real input tokens, reserves exactly once, uses forced Astra function, emits separate GAME/MAKE plans',async()=>{
  const {env:e,events}=env()
  const fetcher=(async(uri:string|URL|Request, init?:RequestInit)=>{
    assert.equal(init?.method,'POST')
    assert.equal(init?.redirect,'error')
    assert.equal((init?.headers as Record<string,string>).Authorization,'Bearer test-secret-123456')
    const value=JSON.parse(String(init?.body))
    assert.equal(value.model,'gpt-6.3-astra')
    assert.equal(value.tool_choice.name,PLAN_TOOL.name)
    assert.equal(value.tools[0].strict,true)
    assert.equal(value.parallel_tool_calls,false)
    assert.equal(value.tools[0].parameters.additionalProperties,false)
    assert.equal(value.tools[0].parameters.required.length,10)
    if(String(uri).endsWith('/input_tokens')) {
      events.push('count')
      return Response.json({object:'response.input_tokens',input_tokens:800})
    }
    events.push('paid')
    assert.equal(value.store,false)
    assert.equal(value.reasoning.effort,'low')
    assert.ok(value.max_output_tokens<=2600)
    return Response.json(completed)
  }) as typeof fetch
  const result=await handle(request(),e as never,fetcher)
  assert.equal(result.status,200)
  const data=await result.json() as Record<string,any>
  assert.deepEqual(events,['count','reserve','paid'])
  assert.equal(data.agent,'WORLDIFACT_NATIVE_AGENT_P0')
  assert.equal(data.plan.suggestedGpu,'A100')
  assert.equal(data.game.status,'PLANNED')
  assert.deepEqual(data.game.detachedPbr,['baseColor','normal','roughness','metallic','ao'])
  assert.deepEqual(data.game.targetResolutions,[4096,8192])
  assert.equal(data.make.actualQuote,null)
  assert.equal(data.execution.runpodJobId,null)
  assert.equal(data.providerUsage.inputTokens,800)
  const duplicate=await handle(request(),e as never,fetcher)
  assert.equal(duplicate.status,409)
  assert.deepEqual(events,['count','reserve','paid','count','reserve'])
})
test('token-count or price gate failure cannot reach any paid provider',async()=>{
  const {env:e,events}=env()
  const fetcher=(async(uri:string|URL|Request)=>{
    assert.ok(String(uri).endsWith('input_tokens'))
    events.push('count')
    return Response.json({object:'response.input_tokens',input_tokens:99_999})
  }) as typeof fetch
  const r=await worldifactAgentApi(request(),e as never,fetcher)
  assert.equal(r?.status,422)
  assert.deepEqual(events,['count'])
})
test('disabled paid mode never reaches OpenAI even when a key is set',async()=>{
  const {env:e}=env()
  e.WORLDIFACT_AGENT_PAID='false'
  const noFetch=(async()=>{throw Error('No provider request')}) as typeof fetch
  const r=await worldifactAgentApi(request(),e as never,noFetch)
  assert.equal(r?.status,503)
  const state=await worldifactAgentApi(new Request('https://worldifact.test/api/agent',{
    headers:{'X-WORLDIFACT-Owner':owner}}),e as never,noFetch)
  assert.equal((await state!.json() as {paidReady:boolean}).paidReady,false)
})
test('paid result unknown never silently retries or fabricates an artifact',async()=>{
  const {env:e,events}=env()
  const fail=(async(uri:string|URL|Request)=>{
    if(String(uri).endsWith('input_tokens')){
      events.push('count')
      return Response.json({object:'response.input_tokens',input_tokens:800})
    }
    events.push('paid')
    throw Error('ambiguous timeout')
  }) as typeof fetch
  const r=await worldifactAgentApi(request(),e as never,fail)
  assert.equal(r?.status,502)
  const body=await r!.json() as {error:string;attemptReserved:boolean;providerChargeUnknown:boolean}
  assert.equal(body.error,'AGENT_PAID_RESULT_UNKNOWN_NO_RETRY')
  assert.equal(body.providerChargeUnknown,true)
  assert.deepEqual(events,['count','reserve','paid'])
})
test('provider must return exactly one validated function plan',async()=>{
  const {env:e}=env()
  const mock=(async(uri:string|URL|Request)=>{
    if(String(uri).endsWith('input_tokens'))
      return Response.json({object:'response.input_tokens',input_tokens:500})
    return Response.json({...completed,output:[{type:'function_call',name:'propose_worldifact_plan',
      call_id:'x',arguments:JSON.stringify({...completePlan,gameWork:[]})}]})
  }) as typeof fetch
  const r=await worldifactAgentApi(request(),e as never,mock)
  assert.equal(r?.status,502)
})
