/** Transactional planning ledger for private R2 archives.
 * NOT an HTTP route. ALL writers must be coordinated before enabling admission.
 * Trusted server payment/R2 readback provenance must be verified outside this module.
 * Never calls Runpod or charges points. Never deletes an artifact.
 */
import type { EntitlementStorage } from './entitlements.ts'
import { mayReserveUserStorage, STORAGE_GLOBAL_PLANNING_GB, type StorageAllowance } from './storageQuota.ts'

const REV = 'worldifact-r2-quota-ledger-v1'
const GLOBAL = 'r2-funded-quota:v1:global'
const ACCOUNT = 'r2-funded-quota:v1:account:'
const CLAIM = 'r2-funded-quota:v1:claim:'
const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/
const HASH = /^[a-f0-9]{64}$/
const GLOBAL_CAP = STORAGE_GLOBAL_PLANNING_GB * 1_000_000_000
const validBytes = (n: unknown): n is number => typeof n === 'number' && Number.isSafeInteger(n) && n >= 0
const sumOK = (...values: number[]): number => {
  if (!values.every(validBytes)) throw new Error('R2_QUOTA_INTEGER_INVALID')
  const sum = values.reduce((a,b) => a+b, 0)
  if (!Number.isSafeInteger(sum)) throw new Error('R2_QUOTA_OVERFLOW')
  return sum
}
function check(ok: unknown, code: string): asserts ok { if (!ok) throw new Error(code) }

export type R2QuotaGlobal = { revision: typeof REV; baselineBytes: number; allocatedBytes: number; heldBytes: number; inventorySha256: string; reconciledAt: number }
export type R2QuotaAccount = { revision: typeof REV; owner: string; importedUsedBytes: number; allocatedBytes: number; heldBytes: number; reconciledAt: number }
export type R2QuotaClaim = { revision: typeof REV; owner: string; jobId: string; objectKey: string; size: number; sha256: string; state: 'held' | 'committed' | 'released'; at: number }
export type R2QuotaInput = { owner: string; jobId: string; objectKey: string; size: number; sha256: string; at: number }
export type VerifiedR2Inventory = { provenance: 'server-verified-complete-r2-inventory'; totalBytes: number; sha256: string; reconciledAt: number }
export type VerifiedAccountInventory = { provenance: 'server-verified-account-r2-inventory'; owner: string; existingBytes: number; reconciledAt: number }
export type VerifiedR2Readback = { provenance: 'server-verified-r2-head'; objectKey: string; size: number; sha256: string }
export type VerifiedR2Nonexistence = { provenance: 'server-verified-r2-not-found'; objectKey: string; at: number }

function requireGlobal(v: R2QuotaGlobal | undefined): R2QuotaGlobal {
  check(v?.revision === REV && validBytes(v.baselineBytes) && validBytes(v.allocatedBytes) &&
    validBytes(v.heldBytes) && HASH.test(v.inventorySha256) &&
    Number.isSafeInteger(v.reconciledAt) && v.reconciledAt > 0 &&
    sumOK(v.baselineBytes, v.allocatedBytes, v.heldBytes) <= GLOBAL_CAP, 'R2_GLOBAL_NOT_RECONCILED')
  return v
}
function requireAccount(v: R2QuotaAccount | undefined, owner: string): R2QuotaAccount {
  check(v?.revision === REV && v.owner === owner && validBytes(v.importedUsedBytes) &&
    validBytes(v.allocatedBytes) && validBytes(v.heldBytes) &&
    Number.isSafeInteger(v.reconciledAt) && v.reconciledAt > 0, 'R2_ACCOUNT_NOT_RECONCILED')
  return v
}
function validateClaim(x: R2QuotaInput) {
  check(UUID.test(x.owner) && UUID.test(x.jobId) && HASH.test(x.sha256) && Number.isSafeInteger(x.at) && x.at > 0 &&
    validBytes(x.size) && x.size > 0 && x.size <= 256 * 1024 * 1024 &&
    x.objectKey.startsWith('accounts/' + x.owner + '/jobs/' + x.jobId + '/artifacts/') &&
    /^accounts\/[a-f0-9-]+\/jobs\/[a-f0-9-]+\/artifacts\/[a-zA-Z0-9._/-]{1,180}$/.test(x.objectKey) &&
    !x.objectKey.includes('..') && !x.objectKey.includes('//'), 'R2_OWNER_OBJECT_SCOPE_REFUSED')
}
const claimKey = (x: R2QuotaInput) => CLAIM + x.owner + ':' + x.jobId + ':' + x.sha256
const accountKey = (owner: string) => ACCOUNT + owner

/** Initialize once from a full audited R2 bucket inventory. Not a user operation.
 * Existing objects remain accounted for at global baseline; to avoid double counting,
 * per-account reconciliations are policy-only and not included in global allocatedBytes.
 * MUST not enable until all uncoordinated R2 writers have been fenced. */
export async function initializeFundedStorage(storage: EntitlementStorage, e: VerifiedR2Inventory) {
  check(e?.provenance === 'server-verified-complete-r2-inventory' && validBytes(e.totalBytes) &&
    e.totalBytes <= GLOBAL_CAP && HASH.test(e.sha256) &&
    Number.isSafeInteger(e.reconciledAt) && e.reconciledAt > 0, 'R2_INVENTORY_EVIDENCE_REQUIRED')
  return storage.transaction(async tx => {
    const existing = await tx.get<R2QuotaGlobal>(GLOBAL)
    if (existing) {
      const v=requireGlobal(existing)
      check(v.inventorySha256 === e.sha256 && v.baselineBytes === e.totalBytes, 'R2_INVENTORY_RECONCILIATION_REQUIRED')
      return v
    }
    const state:R2QuotaGlobal = { revision: REV, baselineBytes:e.totalBytes, allocatedBytes:0,
      heldBytes:0, inventorySha256:e.sha256, reconciledAt:e.reconciledAt }
    await tx.put(GLOBAL,state)
    return state
  })
}

/** Account baseline must come from independently reconciled R2 HEAD/manifest bytes.
 * Require a single global coordinator to perform all transactions in one namespace. */
export async function enrollFundedStorageAccount(storage: EntitlementStorage, e: VerifiedAccountInventory) {
  check(e?.provenance === 'server-verified-account-r2-inventory' && UUID.test(e.owner) &&
    validBytes(e.existingBytes) && e.existingBytes <= GLOBAL_CAP &&
    Number.isSafeInteger(e.reconciledAt) && e.reconciledAt > 0, 'R2_ACCOUNT_INVENTORY_REQUIRED')
  return storage.transaction(async tx => {
    requireGlobal(await tx.get<R2QuotaGlobal>(GLOBAL))
    const existing=await tx.get<R2QuotaAccount>(accountKey(e.owner))
    if (existing) {
      const a=requireAccount(existing,e.owner)
      check(a.importedUsedBytes === e.existingBytes, 'R2_ACCOUNT_BASELINE_CHANGED')
      return a
    }
    const a:R2QuotaAccount={revision:REV,owner:e.owner,importedUsedBytes:e.existingBytes,
      allocatedBytes:0,heldBytes:0,reconciledAt:e.reconciledAt}
    await tx.put(accountKey(e.owner),a)
    return a
  })
}

/** Reserve exactly once before the provider R2 PUT. Unacknowledged writes keep
 * their reservation until a readback OR authoritative nonexistence is proven. */
export async function reserveFundedStorage(storage: EntitlementStorage, x: R2QuotaInput, allowance: StorageAllowance) {
  validateClaim(x)
  return storage.transaction(async tx => {
    const global=requireGlobal(await tx.get<R2QuotaGlobal>(GLOBAL))
    const account=requireAccount(await tx.get<R2QuotaAccount>(accountKey(x.owner)),x.owner)
    const key=claimKey(x)
    const prior=await tx.get<R2QuotaClaim>(key)
    if(prior){
      check(prior.revision===REV && prior.owner===x.owner && prior.jobId===x.jobId &&
        prior.objectKey===x.objectKey && prior.sha256===x.sha256 &&
        prior.size===x.size,'R2_CLAIM_COLLISION')
      check(prior.state!=='released','R2_RELEASED_CLAIM_CANNOT_REUSE')
      return prior
    }
    check(allowance.requiresAtomicUploadAdmission===true &&
      mayReserveUserStorage(allowance,sumOK(account.importedUsedBytes,account.allocatedBytes),
        account.heldBytes,x.size), 'R2_ACCOUNT_QUOTA_OR_FUNDING_EXHAUSTED')
    check(sumOK(global.baselineBytes,global.allocatedBytes,global.heldBytes,x.size)<=GLOBAL_CAP,
      'R2_GLOBAL_PLANNING_CAP_EXCEEDED')
    const claim:R2QuotaClaim={revision:REV,owner:x.owner,jobId:x.jobId,objectKey:x.objectKey,
      size:x.size,sha256:x.sha256,state:'held',at:x.at}
    await tx.put(key,claim)
    await tx.put(GLOBAL,{...global,heldBytes:sumOK(global.heldBytes,x.size)})
    await tx.put(accountKey(x.owner),{...account,heldBytes:sumOK(account.heldBytes,x.size)})
    return claim
  })
}

export async function commitFundedStorage(storage: EntitlementStorage,x:R2QuotaInput,r:VerifiedR2Readback) {
  validateClaim(x)
  check(r?.provenance==='server-verified-r2-head' && r.objectKey===x.objectKey &&
    r.size===x.size && r.sha256===x.sha256,'R2_READBACK_MISMATCH')
  return storage.transaction(async tx=>{
    const global=requireGlobal(await tx.get<R2QuotaGlobal>(GLOBAL))
    const account=requireAccount(await tx.get<R2QuotaAccount>(accountKey(x.owner)),x.owner)
    const key=claimKey(x),c=await tx.get<R2QuotaClaim>(key)
    check(c?.state==='held'||c?.state==='committed','R2_CLAIM_NOT_HELD')
    check(c.objectKey===x.objectKey&&c.size===x.size&&c.sha256===x.sha256,'R2_CLAIM_IDENTITY_CHANGED')
    if(c.state==='committed')return c
    check(global.heldBytes>=x.size && account.heldBytes>=x.size,'R2_HELD_COUNTER_CORRUPT')
    await tx.put(GLOBAL,{...global,heldBytes:global.heldBytes-x.size,
      allocatedBytes:sumOK(global.allocatedBytes,x.size)})
    await tx.put(accountKey(x.owner),{...account,heldBytes:account.heldBytes-x.size,
      allocatedBytes:sumOK(account.allocatedBytes,x.size)})
    await tx.put(key,{...c,state:'committed'})
    return {...c,state:'committed'} as R2QuotaClaim
  })
}

/** Release is ONLY for a verified absent object; never release based on a
 * timeout, cancelled browser tab or provider POST uncertainty. */
export async function releaseAbsentFundedStorage(storage: EntitlementStorage,x:R2QuotaInput,r:VerifiedR2Nonexistence) {
  validateClaim(x)
  check(r?.provenance==='server-verified-r2-not-found'&&r.objectKey===x.objectKey &&
    Number.isSafeInteger(r.at)&&r.at>=x.at,'R2_NONEXISTENCE_PROOF_REQUIRED')
  return storage.transaction(async tx=>{
    const global=requireGlobal(await tx.get<R2QuotaGlobal>(GLOBAL))
    const account=requireAccount(await tx.get<R2QuotaAccount>(accountKey(x.owner)),x.owner)
    const key=claimKey(x),c=await tx.get<R2QuotaClaim>(key)
    check(c?.state==='held'||c?.state==='released','R2_CLAIM_NOT_RELEASABLE')
    check(c.objectKey===x.objectKey&&c.size===x.size&&c.sha256===x.sha256,'R2_CLAIM_IDENTITY_CHANGED')
    if(c.state==='released')return c
    check(global.heldBytes>=x.size && account.heldBytes>=x.size,'R2_HELD_COUNTER_CORRUPT')
    await tx.put(GLOBAL,{...global,heldBytes:global.heldBytes-x.size})
    await tx.put(accountKey(x.owner),{...account,heldBytes:account.heldBytes-x.size})
    await tx.put(key,{...c,state:'released'})
    return {...c,state:'released'} as R2QuotaClaim
  })
}

export async function fundedStorageUsage(storage:EntitlementStorage,owner:string){
  check(UUID.test(owner),'R2_OWNER_INVALID')
  const [globalRaw,accountRaw]=await Promise.all([storage.get<R2QuotaGlobal>(GLOBAL),storage.get<R2QuotaAccount>(accountKey(owner))])
  const global=requireGlobal(globalRaw),account=requireAccount(accountRaw,owner)
  return {globalUsedAndHeldBytes:sumOK(global.baselineBytes,global.allocatedBytes,global.heldBytes),
    globalPlanningCapBytes:GLOBAL_CAP,accountUsedAndHeldBytes:sumOK(account.importedUsedBytes,account.allocatedBytes,account.heldBytes),
    accountReconciledAt:account.reconciledAt}
}
