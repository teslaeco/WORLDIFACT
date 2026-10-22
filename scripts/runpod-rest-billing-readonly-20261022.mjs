/** Single owner-approved REST v1 GET historical serverless billing query.
 * Runpod REST v1 billing is deprecated 2026-11-15, used here only for
 * historical attribution; no resource writes, no GPU invocation.
 */
import {pathToFileURL} from 'node:url'
export const BILLING_URL='https://rest.runpod.io/v1/billing/endpoints?bucketSize=hour&grouping=endpointId&startTime=2026-10-21T00%3A00%3A00Z&endTime=2026-10-22T00%3A00%3A00Z'
const finite=n=>typeof n==='number'&&Number.isFinite(n)&&n>=0&&n<=1000000
export function summarize(v){
 if(!Array.isArray(v)||v.length>5000)return {verified:false,reason:'UNRECOGNIZED_BILLING_SCHEMA'}
 let amount=0,seconds=0,count=0
 for(const row of v){
   if(!row||typeof row!=='object'||Array.isArray(row)||typeof row.time!=='string'||!finite(row.amount) ||
      (row.timeBilledMs!==undefined && ( !Number.isSafeInteger(row.timeBilledMs)||row.timeBilledMs<0 ))){
     return {verified:false,reason:'UNRECOGNIZED_BILLING_ROW'}
   }
   if(!row.time.startsWith('2026-10-21'))continue
   amount+=row.amount;seconds+=(row.timeBilledMs??0)/1000;count++
 }
 if(!finite(amount)||!Number.isFinite(seconds))return {verified:false,reason:'INVALID_BILLING_TOTAL'}
 return {verified:true,revision:'worldifact-runpod-rest-billing-readonly-v1',
   dateUTC:'2026-10-21',billingRowsForDate:count,
   serverlessChargesAcrossAllEndpointsUsd:Number(amount.toFixed(6)),
   totalBilledSeconds:Math.round(seconds),
   exactHistoricalJobInvoiceConfirmed:false,
   matchingDateRowsAbsentDoesNotProveZeroCharges:count===0,
   resourceMutations:0,paidGpuJobsCreated:0,storageWrites:0}
}
async function jsonLimited(response){
 if(!response.ok||!response.headers.get('content-type')?.includes('application/json')){
   await response.body?.cancel().catch(()=>{})
   throw Error('HTTP_OR_CONTENT_TYPE')
 }
 const reader=response.body?.getReader();if(!reader)throw Error('NO_RESPONSE')
 const blocks=[];let count=0
 try{for(;;){const x=await reader.read();if(x.done)break;count+=x.value.byteLength
   if(count>1024*1024)throw Error('TOO_LARGE');blocks.push(x.value)}}
 finally{await reader.cancel().catch(()=>{})}
 const b=new Uint8Array(count);let n=0;for(const x of blocks){b.set(x,n);n+=x.length}
 return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(b))
}
export async function run(apiKey,fetcher=fetch){
 if(typeof apiKey!=='string'||apiKey.length<12||/\s/.test(apiKey))
  return {verified:false,reason:'RUNPOD_PRODUCTION_KEY_UNAVAILABLE'}
 try{
   const result=await fetcher(BILLING_URL,{method:'GET',redirect:'error',
     headers:{Authorization:'Bearer '+apiKey,Accept:'application/json'},
     signal:AbortSignal.timeout(15000)})
   return summarize(await jsonLimited(result))
 }catch{return {verified:false,reason:'RUNPOD_REST_BILLING_READ_UNAVAILABLE',resourceMutations:0,paidGpuJobsCreated:0}}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const result=await run(process.env.RUNPOD_API_KEY);console.log(JSON.stringify(result));if(!result.verified)process.exitCode=2
}
