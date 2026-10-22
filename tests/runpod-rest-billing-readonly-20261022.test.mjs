import{test}from'node:test'
import assert from'node:assert/strict'
import{run,summarize,BILLING_URL}from'../scripts/runpod-rest-billing-readonly-20261022.mjs'
const key='dummy-key-valid-long'
test('strict single read-only GET, 21 Oct date scope, sanitized aggregation',async()=>{
 let calls=0
 const result=await run(key,async(url,options)=>{
 calls++;assert.equal(url,BILLING_URL);assert.equal(options.method,'GET')
 assert.equal(options.body,undefined);assert.equal(options.headers.Authorization,'Bearer '+key)
 return Response.json([
  {time:'2026-10-21T07:00:00Z',amount:1.22,timeBilledMs:360000,endpointId:'private-1'},
  {time:'2026-10-21T08:00:00Z',amount:2.33,timeBilledMs:700000,endpointId:'private-2'},
  {time:'2026-10-20T07:00:00Z',amount:5,timeBilledMs:1000,endpointId:'private-3'}
 ])
 })
 assert.equal(calls,1);assert.equal(result.verified,true)
 assert.equal(result.serverlessChargesAcrossAllEndpointsUsd,3.55)
 assert.equal(result.totalBilledSeconds,1060)
 assert.equal(result.exactHistoricalJobInvoiceConfirmed,false)
 assert.doesNotMatch(JSON.stringify(result),/private|dummy-key/)
})
test('missing date does not assert zero cost',()=>{
 const r=summarize([]);assert.equal(r.verified,true)
 assert.equal(r.matchingDateRowsAbsentDoesNotProveZeroCharges,true)
})
test('invalid data and provider network error fail without retry',async()=>{
 assert.equal(summarize({errors:['private']}).verified,false)
 assert.equal(summarize([{time:'2026-10-21',amount:-3}]).verified,false)
 let count=0
 const out=await run(key,()=>{count++;throw Error('private')})
 assert.equal(count,1);assert.equal(out.verified,false)
 assert.doesNotMatch(JSON.stringify(out),/private/)
})
