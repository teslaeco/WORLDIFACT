import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readProviderBilling, summarizeProviderBilling, RUNPOD_BILLING_QUERY} from '../scripts/runpod-billing-readonly-20261022.mjs'
const key='dummy-test-key-long-enough'
test('only hard-coded read query via one POST; no provider mutations or leaked identifiers', async()=>{
  let calls=0
  const result=await readProviderBilling(key,async(url,init)=>{
    calls++
    assert.equal(url,'https://api.runpod.io/graphql')
    assert.equal(init.method,'POST')
    const body=JSON.parse(init.body)
    assert.deepEqual(Object.keys(body),['query'])
    assert.equal(body.query,RUNPOD_BILLING_QUERY)
    assert.match(body.query,/^query\s/)
    assert.doesNotMatch(body.query,/\bmutation\b|\brun\b|\bcreate\b|\bdelete\b/i)
    assert.equal(init.headers.Authorization,'Bearer '+key)
    return Response.json({data:{myself:{billing:{serverless:[
      {time:'2026-10-21T08:00:00Z',amount:1.2,timeBilledSeconds:900,endpointId:'private-xxx',gpuTypeId:'NVIDIA_H100'},
      {time:'2026-10-21T09:00:00Z',amount:.4,timeBilledSeconds:300,endpointId:'private-yyy',gpuTypeId:'NVIDIA_H100'},
      {time:'2026-10-20T00:00:00Z',amount:9,timeBilledSeconds:1000,endpointId:'other-private',gpuTypeId:'NVIDIA_A100'}
    ]}}}})
  })
  assert.equal(calls,1)
  assert.equal(result.status,'PROVIDER_REPORTED_SERVERLESS_DAY_CHARGES_NOT_JOB_INVOICE')
  assert.equal(result.matchedRows,2)
  assert.equal(result.serverlessDayAmountUsd,1.6)
  assert.equal(result.serverlessDayBilledSeconds,1200)
  assert.equal(result.actualExactJobInvoiceReconciled,false)
  assert.doesNotMatch(JSON.stringify(result),/private-xxx|private-yyy|other-private|dummy-test-key/)
})
test('date absent is UNKNOWN not zero',()=>{
  const v=summarizeProviderBilling({data:{myself:{billing:{serverless:[]}}}})
  assert.equal(v.verified,true)
  assert.match(v.status,/NOT_PROOF_OF_ZERO_CHARGES/)
  assert.equal(v.actualExactJobInvoiceReconciled,false)
})
test('failing schema and invalid rows refuse billing attribution',()=>{
  for (const data of [{}, {errors:[{message:'private'}]}, {data:{myself:{billing:{serverless:[{time:'2026-10-21',amount:-1,timeBilledSeconds:5,endpointId:'hi'}]}}}}])
    assert.equal(summarizeProviderBilling(data).verified,false)
})
test('missing provider key fails closed without fetching',async()=>{
  const v=await readProviderBilling('',()=>{throw Error('should not call')})
  assert.equal(v.verified,false)
})
test('network and HTTP errors are sanitized; no automatic POST retry',async()=>{
  let n=0
  const v=await readProviderBilling(key,async()=>{n++;throw Error('private data')})
  assert.equal(n,1);assert.equal(v.verified,false)
  assert.doesNotMatch(JSON.stringify(v),/private data/)
})
