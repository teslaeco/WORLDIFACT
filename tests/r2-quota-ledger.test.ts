import test from 'node:test'
import assert from 'node:assert/strict'
import type { EntitlementStorage } from '../server/entitlements.ts'
import { storageAllowanceForPayment } from '../server/storageQuota.ts'
import { PLAN_CATALOG } from '../server/generationEconomics.ts'
import { initializeFundedStorage, enrollFundedStorageAccount, reserveFundedStorage,
  commitFundedStorage, releaseAbsentFundedStorage, fundedStorageUsage } from '../server/r2QuotaLedger.ts'

const A='11111111-1111-4111-8111-111111111111'
const B='22222222-2222-4222-8222-222222222222'
const JOB='33333333-3333-4333-8333-333333333333'
const JOB2='44444444-4444-4444-8444-444444444444'
const H='a'.repeat(64)
const inventory=(totalBytes=8_666_913_224)=>({provenance:'server-verified-complete-r2-inventory' as const,totalBytes,sha256:'f'.repeat(64),reconciledAt:1792641600000})
const account=(owner=A, existingBytes=0)=>({provenance:'server-verified-account-r2-inventory' as const,owner,existingBytes,reconciledAt:1792641600000})
const x=(owner=A,jobId=JOB,size=25_000_000)=>({owner,jobId,objectKey:'accounts/'+owner+'/jobs/'+jobId+'/artifacts/original.glb',size,sha256:H,at:1792641700000})
const receipt=()=>({source:'verified-subscription-ledger' as const,plan:'creator' as const,
  amountCents:PLAN_CATALOG.creator.amountCents,awardedPoints:PLAN_CATALOG.creator.credits,
  active:true,billingHold:false,providerDebtCents:0})
const allowance=()=>storageAllowanceForPayment(receipt())

class Memory implements EntitlementStorage {
  data=new Map<string,unknown>()
  private pending:Promise<void>=Promise.resolve()
  get<T>(key:string):Promise<T|undefined> {return Promise.resolve(this.data.get(key) as T|undefined)}
  put(key:string,v:unknown):Promise<void> {this.data.set(key,structuredClone(v));return Promise.resolve()}
  async transaction<T>(callback:(tx:EntitlementStorage)=>Promise<T>):Promise<T>{
    const earlier=this.pending
    let release!:()=>void
    this.pending=new Promise<void>(r=>{release=r})
    await earlier
    try{return await callback(this)}finally{release()}
  }
}
async function ready(initial=8_666_913_224){
  const db=new Memory()
  await initializeFundedStorage(db,inventory(initial))
  await enrollFundedStorageAccount(db,account())
  await enrollFundedStorageAccount(db,account(B))
  return db
}
const readback=(v:ReturnType<typeof x>)=>({provenance:'server-verified-r2-head' as const,
  objectKey:v.objectKey,size:v.size,sha256:v.sha256})
const nonexist=(v:ReturnType<typeof x>)=>({provenance:'server-verified-r2-not-found' as const,objectKey:v.objectKey,at:v.at+1})

test('no quota is admitted before complete, verified bucket and per-account inventory',async()=>{
  const db=new Memory(),v=x()
  await assert.rejects(reserveFundedStorage(db,v,allowance()),/R2_GLOBAL_NOT_RECONCILED/)
  await assert.rejects(initializeFundedStorage(db,{...inventory(),totalBytes:1e12+1}),/R2_INVENTORY_EVIDENCE_REQUIRED/)
  await assert.rejects(initializeFundedStorage(db,{...inventory(),sha256:'wrong'}),/R2_INVENTORY_EVIDENCE_REQUIRED/)
  await initializeFundedStorage(db,inventory())
  await assert.rejects(reserveFundedStorage(db,v,allowance()),/R2_ACCOUNT_NOT_RECONCILED/)
  await enrollFundedStorageAccount(db,account())
  await assert.rejects(enrollFundedStorageAccount(db,account(A,1)),/R2_ACCOUNT_BASELINE_CHANGED/)
  await assert.rejects(initializeFundedStorage(db,inventory(100)),/R2_INVENTORY_RECONCILIATION_REQUIRED/)
})

test('account funding, scoped immutable object key and bounded byte limit fail closed',async()=>{
  const db=await ready(),v=x()
  for(const invalid of [
    {...v,owner:B},
    {...v,objectKey:'accounts/'+A+'/jobs/'+JOB+'/artifacts/../../escape.glb'},
    {...v,objectKey:'jobs/'+A+'/'+JOB+'/outputs/game.glb'},
    {...v,size:257*1024*1024},
    {...v,sha256:'bad'},
    {...v,size:NaN},
  ])await assert.rejects(reserveFundedStorage(db,invalid,allowance()),/R2_OWNER_OBJECT_SCOPE_REFUSED/)
  await assert.rejects(reserveFundedStorage(db,v,storageAllowanceForPayment(null)),/R2_ACCOUNT_QUOTA_OR_FUNDING_EXHAUSTED/)
  assert.equal((await fundedStorageUsage(db,A)).accountUsedAndHeldBytes,0)
})

test('atomic reservation, verified readback and idempotent completion never double-count bytes',async()=>{
  const db=await ready(),v=x()
  const a=allowance()
  const [first,second]=await Promise.all([reserveFundedStorage(db,v,a),reserveFundedStorage(db,v,a)])
  assert.equal(first.state,'held');assert.deepEqual(second,first)
  assert.equal((await fundedStorageUsage(db,A)).accountUsedAndHeldBytes,v.size)
  await assert.rejects(commitFundedStorage(db,v,{...readback(v),sha256:'b'.repeat(64)}),/R2_READBACK_MISMATCH/)
  await commitFundedStorage(db,v,readback(v))
  await commitFundedStorage(db,v,readback(v))
  const status=await fundedStorageUsage(db,A)
  assert.equal(status.accountUsedAndHeldBytes,v.size)
  assert.equal(status.globalUsedAndHeldBytes,8_666_913_224+v.size)
  await assert.rejects(releaseAbsentFundedStorage(db,v,nonexist(v)),/R2_CLAIM_NOT_RELEASABLE/)
})

test('failed/uncertain R2 writes retain held capacity until proven absent',async()=>{
  const db=await ready(),v=x()
  await reserveFundedStorage(db,v,allowance())
  await assert.rejects(releaseAbsentFundedStorage(db,v,{...nonexist(v),objectKey:'other'}),/R2_NONEXISTENCE_PROOF_REQUIRED/)
  assert.equal((await fundedStorageUsage(db,A)).accountUsedAndHeldBytes,v.size)
  await releaseAbsentFundedStorage(db,v,nonexist(v))
  await releaseAbsentFundedStorage(db,v,nonexist(v))
  assert.equal((await fundedStorageUsage(db,A)).accountUsedAndHeldBytes,0)
  await assert.rejects(reserveFundedStorage(db,v,allowance()),/R2_RELEASED_CLAIM_CANNOT_REUSE/)
})

test('all accounts share one 1000GB planning ceiling across serializable reservations',async()=>{
  const db=await ready(999_840_000_000)
  const a=x(A,JOB,100_000_000),b=x(B,JOB2,100_000_000)
  const settled=await Promise.allSettled([reserveFundedStorage(db,a,allowance()),reserveFundedStorage(db,b,allowance())])
  assert.equal(settled.filter(r=>r.status==='fulfilled').length,1)
  assert.equal(settled.filter(r=>r.status==='rejected').length,1)
  const report=await fundedStorageUsage(db,A)
  assert.equal(report.globalPlanningCapBytes,1_000_000_000_000)
  assert.equal(report.globalUsedAndHeldBytes,999_940_000_000)
})

test('existing owner content consumes the funded allowance, no destructive reset on expiry',async()=>{
  const db=await ready()
  const c=await enrollFundedStorageAccount(db,account(A))
  assert.equal(c.importedUsedBytes,0)
  const db2=new Memory()
  await initializeFundedStorage(db2,inventory())
  await enrollFundedStorageAccount(db2,account(A,5_000_000_000))
  await assert.rejects(reserveFundedStorage(db2,x(),allowance()),/R2_ACCOUNT_QUOTA_OR_FUNDING_EXHAUSTED/)
  const before=await fundedStorageUsage(db2,A)
  assert.equal(before.accountUsedAndHeldBytes,5_000_000_000)
  assert.equal(db2.data.size,2)
})
