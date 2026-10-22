/** Owner-authorized RUNPOD billing READ-ONLY GraphQL query.
 * GraphQL HTTP POST carries only a hard-coded "query", NEVER a mutation.
 * Prints day-level aggregate ONLY (no user/account, endpoint, instance IDs, secrets,
 * invoices, other days or raw API errors).
 */
import { pathToFileURL } from 'node:url'

export const RUNPOD_BILLING_ORIGIN = 'https://api.runpod.io/graphql'
export const RUNPOD_BILLING_QUERY = 'query WorldifactServerlessBillingRead { myself { billing { serverless(input: { groupBy: ENDPOINT }) { time amount timeBilledSeconds endpointId gpuTypeId } } } }'
export const BILLING_DATE = '2026-10-21'
const MAX_RESPONSE_BYTES = 524288
const safe = value => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 1_000_000

export function summarizeProviderBilling(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value) || value.errors ||
      !value.data?.myself?.billing || !Array.isArray(value.data.myself.billing.serverless))
    return { verified: false, status: 'PROVIDER_BILLING_SCHEMA_OR_AUTH_UNVERIFIED', targetDate: BILLING_DATE }
  const rows = value.data.myself.billing.serverless
  if (rows.length > 5000) return { verified: false, status: 'PROVIDER_BILLING_RESULTS_OVER_LIMIT', targetDate: BILLING_DATE }
  const matches = []
  for (const row of rows) {
    if (!row || typeof row !== 'object' || Array.isArray(row) ||
        (row.time !== null && typeof row.time !== 'string') ||
        !safe(row.amount) || !Number.isSafeInteger(row.timeBilledSeconds) ||
        row.timeBilledSeconds < 0 || row.timeBilledSeconds > 20_000_000 ||
        (row.endpointId !== null && typeof row.endpointId !== 'string')) {
      return { verified: false, status: 'PROVIDER_BILLING_ROW_INVALID', targetDate: BILLING_DATE }
    }
    if (row.time && row.time.startsWith(BILLING_DATE)) matches.push(row)
  }
  if (!matches.length) return {
    verified: true, status: 'NO_DATE_MATCH_IN_PROVIDER_RESPONSE_NOT_PROOF_OF_ZERO_CHARGES',
    targetDate: BILLING_DATE, providerRowsReceived: rows.length, matchedRows: 0,
    actualExactJobInvoiceReconciled: false
  }
  const total = matches.reduce((sum, row) => sum + row.amount, 0)
  const billedSeconds = matches.reduce((sum, row) => sum + row.timeBilledSeconds, 0)
  if (!safe(total) || !Number.isSafeInteger(billedSeconds)) return {
    verified: false, status: 'PROVIDER_BILLING_AGGREGATE_INVALID', targetDate: BILLING_DATE
  }
  return {
    verified: true, status: 'PROVIDER_REPORTED_SERVERLESS_DAY_CHARGES_NOT_JOB_INVOICE',
    targetDate: BILLING_DATE, providerRowsReceived: rows.length,
    matchedRows: matches.length, serverlessDayAmountUsd: Number(total.toFixed(6)),
    serverlessDayBilledSeconds: billedSeconds,
    actualExactJobInvoiceReconciled: false, providerApiCalls: 1,
    paidInferenceCreated: 0, providerResourceMutations: 0
  }
}

async function readBoundedJSON(response) {
  if (!response.ok || !response.headers.get('content-type')?.toLowerCase().includes('application/json')) {
    await response.body?.cancel().catch(()=>{})
    throw new Error('RUNPOD_BILLING_HTTP_OR_CONTENT_TYPE_FAILURE')
  }
  const reader = response.body?.getReader()
  if (!reader) throw new Error('RUNPOD_BILLING_EMPTY_RESPONSE')
  const chunks = []; let len = 0
  try {
    for (;;) {
      const part = await reader.read()
      if (part.done) break
      len += part.value.byteLength
      if (len > MAX_RESPONSE_BYTES) throw new Error('RUNPOD_BILLING_RESPONSE_OVERSIZED')
      chunks.push(part.value)
    }
  } finally { await reader.cancel().catch(()=>{}) }
  const bytes = new Uint8Array(len)
  let at = 0
  for (const chunk of chunks) { bytes.set(chunk, at); at += chunk.length }
  try { return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes)) }
  catch { throw new Error('RUNPOD_BILLING_INVALID_JSON') }
}

export async function readProviderBilling(apiKey, fetcher=fetch) {
  if (typeof apiKey !== 'string' || apiKey.length < 12 || /\s/.test(apiKey))
    return { verified:false,status:'RUNPOD_PRODUCTION_KEY_UNAVAILABLE',targetDate:BILLING_DATE }
  let response
  try {
    response = await fetcher(RUNPOD_BILLING_ORIGIN, {
      method:'POST',redirect:'error', signal:AbortSignal.timeout(15000),
      headers: {Authorization:'Bearer '+apiKey,'Content-Type':'application/json',Accept:'application/json'},
      body: JSON.stringify({query:RUNPOD_BILLING_QUERY})
    })
    return summarizeProviderBilling(await readBoundedJSON(response))
  } catch {
    return {verified:false,status:'RUNPOD_BILLING_READ_UNAVAILABLE_OR_UNSUPPORTED',targetDate:BILLING_DATE,
      providerResourceMutations:0,paidInferenceCreated:0}
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const result = await readProviderBilling(process.env.RUNPOD_API_KEY)
  process.stdout.write(JSON.stringify(result)+'\n')
  if (!result.verified) process.exitCode = 2
}
