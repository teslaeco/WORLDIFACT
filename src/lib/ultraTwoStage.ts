/** Proposed WORLDIFACT ULTRA v2: geometry and texture are separate, explicitly
 * priced jobs. Pure, inert contract only: this module never reserves points,
 * invokes a provider, grants codes, or enables production stage execution.
 * No historical v1 receipt or 250-point price may be reinterpreted.
 */
export const ULTRA_SPLIT_REVISION = 'ultra-two-stage-v1' as const
export const ULTRA_SPLIT_PRICE = Object.freeze({
  geometryPoints: 150,
  texturePoints: 100,
  totalPoints: 250,
  textureWithoutGeometryPoints: 0,
} as const)

export type UltraStageName = 'geometry' | 'texture'
export type UltraStagePhase = 'absent' | 'staged' | 'authorized' | 'queued'
  | 'processing' | 'succeeded' | 'failed' | 'cost-review'
export type UltraResult = { revision: typeof ULTRA_SPLIT_REVISION; stage: UltraStageName; jobId: string;
  ownerBinding: string; requestSha256: string; artifactSha256: string; durable: true; validated: true }
export type UltraStageSnapshot = {
  jobId: string
  ownerBinding: string
  requestSha256: string
  geometry: UltraStagePhase
  texture: UltraStagePhase
  /** A texture job never references a screenshot or mutable current model. */
  geometryResult?: UltraResult
  /** A saved textured GLB must be verified separately. */
  textureResult?: UltraResult & {geometrySha256: string}
  /** Idempotent account/provider costs have not been independently reconciled. */
  settlementUnconfirmed: boolean
  /** A separate signed voucher/balance review can block new admissions. */
  currentAccountReview: boolean
}
export type UltraStageDecision =
  | {action: 'block'; reason: 'UNVERIFIED_ACCOUNT' | 'UNCONFIRMED_COST' | 'WRONG_IDENTITY' | 'INVALID_GEOMETRY_RESULT' | 'INVALID_TEXTURE_RESULT'}
  | {action: 'recover'; stage: UltraStageName; phase: Exclude<UltraStagePhase, 'absent' | 'succeeded'>}
  | {action: 'quote'; stage: UltraStageName; points: 150 | 100; requiresExplicitConsent: true; paidCalls: 0}
  | {action: 'complete'; geometrySha256: string; textureSha256: string}

const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-[1-8][a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/
const SHA=/^[a-f0-9]{64}$/
function bound(result: UltraResult, snapshot: UltraStageSnapshot, stage: UltraStageName): boolean {
  return result.revision===ULTRA_SPLIT_REVISION && result.stage===stage &&
    result.jobId===snapshot.jobId && result.ownerBinding===snapshot.ownerBinding &&
    result.requestSha256===snapshot.requestSha256 &&
    SHA.test(result.artifactSha256) && result.durable===true && result.validated===true
}
export function decideUltraStage(s: UltraStageSnapshot): UltraStageDecision {
  if (!UUID.test(s.jobId) || !SHA.test(s.ownerBinding) || !SHA.test(s.requestSha256))
    return {action:'block',reason:'WRONG_IDENTITY'}
  if (s.currentAccountReview) return {action:'block',reason:'UNVERIFIED_ACCOUNT'}
  if (s.settlementUnconfirmed) return {action:'block',reason:'UNCONFIRMED_COST'}
  if (s.geometry==='absent') {
    if (s.texture!=='absent' || s.geometryResult || s.textureResult)
      return {action:'block',reason:'INVALID_GEOMETRY_RESULT'}
    return {action:'quote',stage:'geometry',points:ULTRA_SPLIT_PRICE.geometryPoints,requiresExplicitConsent:true,paidCalls:0}
  }
  if (s.geometry!=='succeeded') {
    if (s.texture!=='absent' || s.geometryResult || s.textureResult)
      return {action:'block',reason:'INVALID_GEOMETRY_RESULT'}
    return {action:'recover',stage:'geometry',phase:s.geometry}
  }
  if (!s.geometryResult || !bound(s.geometryResult,s,'geometry'))
    return {action:'block',reason:'INVALID_GEOMETRY_RESULT'}
  if (s.texture==='absent') {
    if (s.textureResult) return {action:'block',reason:'INVALID_TEXTURE_RESULT'}
    return {action:'quote',stage:'texture',points:ULTRA_SPLIT_PRICE.texturePoints,requiresExplicitConsent:true,paidCalls:0}
  }
  if (s.texture!=='succeeded') {
    if (s.textureResult) return {action:'block',reason:'INVALID_TEXTURE_RESULT'}
    return {action:'recover',stage:'texture',phase:s.texture}
  }
  if (!s.textureResult || !bound(s.textureResult,s,'texture') ||
      s.textureResult.geometrySha256!==s.geometryResult.artifactSha256)
    return {action:'block',reason:'INVALID_TEXTURE_RESULT'}
  return {action:'complete',geometrySha256:s.geometryResult.artifactSha256,textureSha256:s.textureResult.artifactSha256}
}
