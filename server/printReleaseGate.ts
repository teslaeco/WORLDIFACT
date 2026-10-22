/** Trusted-backend print acceptance gate. 3D GAME assets do not inherit print status.
 * This module never performs inference, storage, billing or slicing.
 * Call only with independent signed/verified R2 + slicer evidence, not client JSON.
 */
export const PRINT_ACCEPTANCE_REVISION = 'worldifact-print-slicer-gate-v1'
const SHA = /^[a-f0-9]{64}$/
const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/
const int = (n: unknown, min: number, max: number): n is number => typeof n === 'number' &&
  Number.isSafeInteger(n) && n >= min && n <= max
const decimal = (n: unknown, min: number, max: number): n is number => typeof n === 'number' &&
  Number.isFinite(n) && n >= min && n <= max

export type PrintPart = Readonly<{
  owner: string
  modelId: string
  partId: string
  originalGlbSha256: string
  stlSha256: string
  stlBytes: number
  units: 'mm'
  geometry: {
    revision: 'worldifact-print-geometry-v1'
    geometryPassed: true
    printReady: false
    nonmanifoldEdges: 0
    windingDefects: 0
    triangles: number
    volumeMm3: number
    boundsMm: readonly [number, number, number]
    status: 'AWAITING_SLICER_AND_THICKNESS_VALIDATION'
  }
  wallAudit: {
    engine: 'blender-3d-print-toolbox'
    sourceSha256: string
    selfIntersections: 0
    thinFeatures: 0
    minWallMm: number
  }
  slice: {
    engine: 'PrusaSlicer' | 'OrcaSlicer' | 'Cura'
    sourceStlSha256: string
    gcodeSha256: string
    gcodeBytes: number
    success: true
    warnings: readonly string[]
    layers: number
    supportsReviewed: true
    bedMm: readonly [number, number, number]
    nozzleMm: number
    layerHeightMm: number
    material: 'PLA' | 'PETG' | 'ABS'
    predictedSeconds: number
  }
}>
export type PrintAssembly = Readonly<{
  owner: string
  modelId: string
  inputModelSha256: string
  parts: readonly PrintPart[]
  assemblyDrawingSha256: string
  tolerancesReviewed: true
  noMissingParts: true
}>
export type PrintGateResult = Readonly<{
  revision: typeof PRINT_ACCEPTANCE_REVISION
  eligibleForOperatorPrintReview: boolean
  printReady: false
  status: 'SLICER_VERIFIED_OPERATOR_REVIEW_REQUIRED' | 'PRINT_VALIDATION_REFUSED'
  checkedParts: number
  reason?: string
}>
const refused = (reason: string): PrintGateResult => ({
  revision:PRINT_ACCEPTANCE_REVISION,eligibleForOperatorPrintReview:false,
  printReady:false,status:'PRINT_VALIDATION_REFUSED',checkedParts:0,reason,
})
export function evaluatePrintAssembly(input: PrintAssembly | null): PrintGateResult {
  if (!input || !UUID.test(input.owner) || !UUID.test(input.modelId) ||
    !SHA.test(input.inputModelSha256) || !SHA.test(input.assemblyDrawingSha256) ||
    input.tolerancesReviewed !== true || input.noMissingParts !== true ||
    !Array.isArray(input.parts) || !int(input.parts.length,1,80))
    return refused('ASSEMBLY_AND_OWNER_EVIDENCE_REQUIRED')
  const parts=new Set<string>()
  for (const p of input.parts) {
    if (!p || p.owner !== input.owner || p.modelId !== input.modelId ||
      !/^[a-z0-9][a-z0-9-]{0,71}$/.test(p.partId) || parts.has(p.partId) ||
      p.originalGlbSha256 !== input.inputModelSha256 ||
      !SHA.test(p.stlSha256) || !int(p.stlBytes,134,256*1024*1024) || p.units !== 'mm')
      return refused('PART_IDENTITY_OR_MM_INVALID')
    parts.add(p.partId)
    const g=p.geometry,w=p.wallAudit,s=p.slice
    if (!g || g.revision !== 'worldifact-print-geometry-v1' || g.geometryPassed !== true ||
      g.printReady !== false || g.nonmanifoldEdges !== 0 || g.windingDefects !== 0 ||
      g.status !== 'AWAITING_SLICER_AND_THICKNESS_VALIDATION' ||
      !int(g.triangles,4,3_000_000) || !decimal(g.volumeMm3,0.001,1e12) ||
      !Array.isArray(g.boundsMm) || g.boundsMm.length !== 3 ||
      !g.boundsMm.every((n: unknown)=>decimal(n,0.01,5000)))
      return refused('STL_MANIFOLD_OR_VOLUME_FAILED')
    if (!w || w.engine !== 'blender-3d-print-toolbox' || w.sourceSha256 !== p.stlSha256 ||
      w.selfIntersections !== 0 || w.thinFeatures !== 0 ||
      !decimal(w.minWallMm,0.4,1000))
      return refused('WALL_OR_INTERSECTION_NOT_VERIFIED')
    if (!s || !['PrusaSlicer','OrcaSlicer','Cura'].includes(s.engine) ||
      s.success !== true || s.sourceStlSha256 !== p.stlSha256 ||
      !SHA.test(s.gcodeSha256) || !int(s.gcodeBytes,200,2_000_000_000) ||
      !Array.isArray(s.warnings) || s.warnings.length !== 0 ||
      !int(s.layers,1,300_000) || s.supportsReviewed !== true ||
      !Array.isArray(s.bedMm) || s.bedMm.length !== 3 ||
      !s.bedMm.every((n: unknown)=>decimal(n,10,5000)) ||
      !decimal(s.nozzleMm,0.25,1.5) || !decimal(s.layerHeightMm,0.04,0.8) ||
      s.layerHeightMm > s.nozzleMm * 0.8 ||
      w.minWallMm < 2 * s.nozzleMm ||
      !['PLA','PETG','ABS'].includes(s.material) ||
      !int(s.predictedSeconds,1,7*24*3600))
      return refused('SLICER_OR_TOOLPATH_NOT_VERIFIED')
    if (g.boundsMm.some((dimension: number,index: number)=>dimension>s.bedMm[index]))
      return refused('PRINT_BED_FIT_FAILED')
  }
  return {revision:PRINT_ACCEPTANCE_REVISION,eligibleForOperatorPrintReview:true,
    printReady:false,status:'SLICER_VERIFIED_OPERATOR_REVIEW_REQUIRED',checkedParts:parts.size}
}
