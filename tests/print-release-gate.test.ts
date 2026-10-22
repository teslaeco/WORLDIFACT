import test from 'node:test'
import assert from 'node:assert/strict'
import { evaluatePrintAssembly, PRINT_ACCEPTANCE_REVISION } from '../server/printReleaseGate.ts'

const owner='11111111-1111-4111-8111-111111111111'
const id='22222222-2222-4222-8222-222222222222'
const sh='a'.repeat(64),stl='b'.repeat(64),toolpath='c'.repeat(64),assembly='d'.repeat(64)
const valid=()=>({
  owner,modelId:id,inputModelSha256:sh,assemblyDrawingSha256:assembly,
  tolerancesReviewed:true as const,noMissingParts:true as const,
  parts:[{owner,modelId:id,partId:'body',originalGlbSha256:sh,stlSha256:stl,stlBytes:58000,units:'mm' as const,
    geometry:{revision:'worldifact-print-geometry-v1' as const,geometryPassed:true as const,printReady:false as const,
      nonmanifoldEdges:0 as const,windingDefects:0 as const,triangles:1000,volumeMm3:59000,
      boundsMm:[80,50,100] as [number,number,number],status:'AWAITING_SLICER_AND_THICKNESS_VALIDATION' as const},
    wallAudit:{engine:'blender-3d-print-toolbox' as const,sourceSha256:stl,selfIntersections:0 as const,
      thinFeatures:0 as const,minWallMm:1.2},
    slice:{engine:'PrusaSlicer' as const,sourceStlSha256:stl,gcodeSha256:toolpath,
      gcodeBytes:100000,success:true as const,warnings:[] as string[],layers:560,
      supportsReviewed:true as const,bedMm:[220,220,250] as [number,number,number],
      nozzleMm:.4,layerHeightMm:.2,material:'PLA' as const,predictedSeconds:8500}}]
})
test('a fully validated STL and slicer toolpath still require physical/operator QA',()=>{
  const x=evaluatePrintAssembly(valid())
  assert.equal(x.revision,PRINT_ACCEPTANCE_REVISION)
  assert.equal(x.eligibleForOperatorPrintReview,true)
  assert.equal(x.checkedParts,1)
  assert.equal(x.printReady,false)
  assert.equal(x.status,'SLICER_VERIFIED_OPERATOR_REVIEW_REQUIRED')
})
test('a GLB mesh, a printer screenshot, or invented dimensions are never print-ready',()=>{
  const p=valid()
  for(const bad of [
    null, {...p,parts:[]}, {...p,owner:'different'}, {...p,inputModelSha256:'0'.repeat(64)},
    {...p,assemblyDrawingSha256:'bad'}, {...p,tolerancesReviewed:false},
    {...p,parts:[{...p.parts[0],units:'m'}]},
    {...p,parts:[{...p.parts[0],originalGlbSha256:stl}]},
    {...p,parts:[{...p.parts[0],geometry:{...p.parts[0].geometry,geometryPassed:false}}]},
    {...p,parts:[{...p.parts[0],geometry:{...p.parts[0].geometry,nonmanifoldEdges:1}}]},
    {...p,parts:[{...p.parts[0],wallAudit:{...p.parts[0].wallAudit,selfIntersections:1}}]},
    {...p,parts:[{...p.parts[0],wallAudit:{...p.parts[0].wallAudit,minWallMm:.5}}]},
    {...p,parts:[{...p.parts[0],slice:{...p.parts[0].slice,warnings:['repair']} }]},
    {...p,parts:[{...p.parts[0],slice:{...p.parts[0].slice,sourceStlSha256:sh}}]},
    {...p,parts:[{...p.parts[0],slice:{...p.parts[0].slice,success:false}}]},
    {...p,parts:[{...p.parts[0],slice:{...p.parts[0].slice,bedMm:[50,50,50]}}]},
    {...p,parts:[{...p.parts[0],slice:{...p.parts[0].slice,layerHeightMm:.6}}]},
    {...p,parts:[{...p.parts[0],slice:{...p.parts[0].slice,gcodeSha256:'bad'}}]},
    {...p,parts:[p.parts[0],p.parts[0]]},
  ]){const actual=evaluatePrintAssembly(bad as any);assert.equal(actual.printReady,false);assert.equal(actual.eligibleForOperatorPrintReview,false)}
})
test('each printable chess/map part must individually pass and have unique identity',()=>{
  const p=valid()
  const second=structuredClone(p.parts[0]);second.partId='left-leg'
  const all={...p,parts:[...p.parts,second]}
  assert.equal(evaluatePrintAssembly(all).checkedParts,2)
  all.parts[1].slice.gcodeSha256='wrong'
  assert.equal(evaluatePrintAssembly(all as any).eligibleForOperatorPrintReview,false)
})
