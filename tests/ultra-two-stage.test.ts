import test from 'node:test'
import assert from 'node:assert/strict'
import {ULTRA_SPLIT_REVISION,ULTRA_SPLIT_PRICE,decideUltraStage,type UltraStageSnapshot,type UltraResult} from '../src/lib/ultraTwoStage.ts'

const jobId='40ac0521-47bc-4106-88ba-133cb76069e2'
const ownerBinding='a'.repeat(64),requestSha256='b'.repeat(64)
const geometryHash='c'.repeat(64),textureHash='d'.repeat(64)
const row=(changes: Partial<UltraStageSnapshot> = {}): UltraStageSnapshot=>({jobId,ownerBinding,requestSha256,geometry:'absent',texture:'absent',settlementUnconfirmed:false,currentAccountReview:false,...changes})
const geo: UltraResult={revision:ULTRA_SPLIT_REVISION,stage:'geometry',jobId,ownerBinding,requestSha256,artifactSha256:geometryHash,durable:true,validated:true}
const tex: UltraResult & {geometrySha256:string}={revision:ULTRA_SPLIT_REVISION,stage:'texture',jobId,ownerBinding,requestSha256,artifactSha256:textureHash,geometrySha256:geometryHash,durable:true,validated:true}
test('inert v2 contract exactly splits 150+100 with no provider calls',()=>{
  assert.deepEqual([ULTRA_SPLIT_PRICE.geometryPoints,ULTRA_SPLIT_PRICE.texturePoints,ULTRA_SPLIT_PRICE.totalPoints],[150,100,250])
  assert.deepEqual(decideUltraStage(row()),{action:'quote',stage:'geometry',points:150,requiresExplicitConsent:true,paidCalls:0})
})
test('STAGE, START and other incomplete geometry states cannot charge for texture',()=>{
  for(const geometry of ['staged','authorized','queued','processing','failed','cost-review'] as const){
    const result=decideUltraStage(row({geometry}))
    assert.equal(result.action,'recover')
    assert.equal(result.stage,'geometry')
  }
})
test('only durable, validated, identity-bound geometry unlocks texture 100-point quote',()=>{
  assert.deepEqual(decideUltraStage(row({geometry:'succeeded',geometryResult:geo})),{action:'quote',stage:'texture',points:100,requiresExplicitConsent:true,paidCalls:0})
  for(const changes of [{ownerBinding:'e'.repeat(64)},{requestSha256:'e'.repeat(64)},{artifactSha256:'wrong'},{durable:false},{validated:false},{stage:'texture'},{jobId:'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'}]){
    assert.deepEqual(decideUltraStage(row({geometry:'succeeded',geometryResult:{...geo,...changes} as UltraResult})),{action:'block',reason:'INVALID_GEOMETRY_RESULT'})
  }
})
test('once geometry fails, texture reservation remains absent',()=>{
  const s=row({geometry:'failed',texture:'absent'})
  assert.deepEqual(decideUltraStage(s),{action:'recover',stage:'geometry',phase:'failed'})
  assert.deepEqual(decideUltraStage({...s,texture:'staged'}),{action:'block',reason:'INVALID_GEOMETRY_RESULT'})
})
test('texture START can never run twice when one receipt already exists',()=>{
  for(const phase of ['staged','authorized','queued','processing','failed','cost-review'] as const){
    const result=decideUltraStage(row({geometry:'succeeded',geometryResult:geo,texture:phase}))
    assert.deepEqual(result,{action:'recover',stage:'texture',phase})
  }
})
test('saved 3D is complete only with validated texture bound to exact geometry bytes',()=>{
  assert.deepEqual(decideUltraStage(row({geometry:'succeeded',geometryResult:geo,texture:'succeeded',textureResult:tex})),{action:'complete',geometrySha256:geometryHash,textureSha256:textureHash})
  assert.deepEqual(decideUltraStage(row({geometry:'succeeded',geometryResult:geo,texture:'succeeded',textureResult:{...tex,geometrySha256:'e'.repeat(64)}})),{action:'block',reason:'INVALID_TEXTURE_RESULT'})
})
test('unverified ledger blocks all new quote including post-geometry texture',()=>{
  assert.deepEqual(decideUltraStage(row({settlementUnconfirmed:true})),{action:'block',reason:'UNCONFIRMED_COST'})
  assert.deepEqual(decideUltraStage(row({geometry:'succeeded',geometryResult:geo,currentAccountReview:true})),{action:'block',reason:'UNVERIFIED_ACCOUNT'})
})
