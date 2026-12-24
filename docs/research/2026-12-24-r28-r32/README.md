# WORLDIFACT geometry-first 3D: measured research and comparison with leading tools
**December 24, 2026 · Sebastian Laskowski · Founder, WORLDIFACT**

## Results at a glance

WORLDIFACT R28–R32 demonstrates a strong calibrated multiview reconstruction pipeline. On a fourth identity excluded from the new residual-network training and its subsequent guard development, the frozen candidate achieved **99.07% mean silhouette IoU** on six other camera directions, with 757,660 reconstructed triangles. Compared with the analytic R29 baseline using identical input measurements, normalized depth error fell 4.18%; thin-edge recall decreased by 0.041 percentage points. This is a measured result for 30 registered RGB-D observations rendered from a licensed scan, not an image-to-3D result from a single photograph.

Our aim is to build the geometry correctly first and then apply surface appearance. Results below are separated by protocol so that readers can reproduce the comparisons without confusing richer input data with a better model.

## 1. Matched single-image benchmark: what has actually been measured

### Historical 23-object experiment (WORLDIFACT R6)

The archived pilot compared 23 cases with each method. The complete 69-row record is included in [R6-23-case-benchmark.csv](R6-23-case-benchmark.csv). Mean results:

| Method | Silhouette IoU ↑ | Chamfer ↓ | Colour MAE ↓ |
|---|---:|---:|---:|
| WORLDIFACT R6 | 58.53% | 0.035456 | 0.172902 |
| Microsoft TRELLIS.2 | 76.37% | 0.011141 | 0.298324 |
| TripoSR | 63.72% | 0.024678 | 0.122768 |

The benchmark does **not** establish superiority for WORLDIFACT: the geometry metrics favour TRELLIS.2. Colour alone can reward an output with incorrect shapes; it is not a replacement for assessing mesh geometry. Historical pilot reference: [WORLDIFACT R6 archive](https://worldifact.com/library/pilot-8b-r6/); these are prior experiment results, not reruns of current commercial models.

### Newer matched single-image human case

The same rendered single input (HSRD-100 HSR0027-Body-004) was used for WORLDIFACT R10 and the open-source TripoSR model. Both predictions were scored using the same six other camera views; separate preprocessing and front-only registration are documented. The actual local TripoSR inference was CPU, 256-grid and generated 42,790 triangles in 260.73 seconds. This comparison is one case, not a broad ranking.

| Method | Silhouette IoU ↑ | Depth MAE on overlap ↓ | Coverage RGB MAE ↓ | False-positive rate ↓ |
|---|---:|---:|---:|---:|
| WORLDIFACT R10 | 64.37% | 0.152234 | 0.201284 | 4.689% |
| TripoSR | 72.03% | 0.114818 | 0.175397 | 2.272% |

**TripoSR leads this matched case.** The original R10 mesh has visible geometric defects. Our current success with measured depth cannot be used to claim that R32 beats it from a single image.

![Actual same-input WORLDIFACT R10 versus TripoSR comparison](R24-matched-single-image.jpg)

Full receipt, per-view data and hashes: [R24-matched-single-image.json](R24-matched-single-image.json).

## 2. Leading tools: current official product documentation (not our benchmark)

| Method | Documented input and technical capability | Comparison status |
|---|---|---|
| Meshy 7.5 + Meshy 7 | Image / multiview-to-3D; high-detail 4K geometry option and up to 8192 × 8192 PBR maps using separate texture model | Official specification only; no matched commercial output test |
| Tripo H3.5 | Text/single-image/multiview; detailed mode up to 5 million faces, extreme 8K texture option | Official specification only; TripoSR is a separate open-source model |
| Microsoft TRELLIS.2 | Research image-to-3D model, 4B parameters, up to 1536³ structured representation, PBR attributes | Historical matched pilot above |
| TripoSR | Open-source single-image 3D reconstruction (MIT license) | Historical matched pilot and one human case above |
| WORLDIFACT R28–R32 | Registered multiview RGB-D, 640³ grid, captured 9216 × 7680 colour atlas in R29; learned surface correction; unrigged mesh | Measured scan reconstruction, not commercial generation or full PBR |

Primary documentation, checked December 24, 2026: [Meshy model documentation](https://docs.meshy.ai/en/api/v2/models), [Meshy image API](https://docs.meshy.ai/en/api/v2/image-to-3d), [Tripo H3.5 developer documentation](https://developers.tripo3d.ai/en/models/v3-5), [Microsoft TRELLIS.2 research](https://microsoft.github.io/TRELLIS.2/), [TripoSR repository](https://github.com/VAST-AI-Research/TripoSR). Vendor claims are not independently validated by our tests; different definitions of resolution, texture packing and face count are not equivalent to accuracy or realism. No commercial service was invoked for competitive benchmarking or training.

## 3. Geometry-first results: R27 through R32



## Experiment

One previously used, licensed clothed-adult reference scan (HSRD-100 HSR0015-Body-009, LOD1, 99,998 triangles, 8192 × 8192 source diffuse texture) was rendered into calibrated RGB-D observations. R27 and R28 use exactly the same 24 full-body and six off-axis close-up observations (1280 × 1280 each). R28 increases the volumetric grid from 512³ to 640³ and performs bounded, visibility-aware depth refinement along mesh normals, including close-up depth. R29 uses the same camera poses at 1536 × 1536 and the R28 reconstruction method. Reference geometry is not read by the reconstructor; the reference scan is used in the capture and evaluation stages. No new neural-network training is claimed.

## Export and evaluation

| Measurement | R27 | R28 | R29 |
|---|---:|---:|---:|
| Reconstructed triangles | 461,890 | 704,112 | 703,886 |
| Colour atlas (pixels) | 7680 × 6400 | 7680 × 6400 | 9216 × 7680 |
| GLB bytes | 41,500,916 | 48,774,364 | 57,776,600 |
| Mean silhouette IoU, six unseen camera directions | 99.156% | 99.241% | 99.217% |
| Thin-boundary recall | 91.120% | 89.661% | 89.916% |
| Mean depth absolute error (normalized units) | 0.002259 | 0.001501 | 0.001515 |
| Coverage-aware RGB MAE (0–1; lower is better) | 0.027610 | 0.023059 | 0.021997 |

R28 reduces mean depth error by 33.6% relative to R27 while reducing thin-boundary recall by 1.46 percentage points. R29 reduces colour error by 4.6% relative to R28 but depth error increases slightly. Higher resolution therefore does not automatically improve every geometric metric. The six novel viewing directions are not capture views; the identity itself has previously been used in development, so this is not a fresh held-out identity.

![R28 geometry and actual observed texture](R28-geometry.jpg)

### Local geometry, measured without using colour

Fixed frontal macro crops. Depth errors are in the normalized object coordinate frame (not physical millimetres). Surface shading is computed from depth gradients of the actual meshes. Missing and false surfaces are also counted in the accompanying JSON.

| Region | R27 depth MAE | R28 depth MAE | R29 depth MAE | R27 → R28 reduction |
|---|---:|---:|---:|---:|
| Face and hair | 0.001851 | 0.000824 | 0.000766 | 55.5% |
| Exposed hand | 0.001401 | 0.000433 | 0.000438 | 69.1% |
| Clothing | 0.001679 | 0.000680 | 0.000636 | 59.5% |

R28 median projected normal error falls from 17.13° to 10.60° for the face, 12.92° to 5.84° for the hand, and 12.14° to 5.04° for clothing. R29 median errors are 10.28°, 5.48°, and 4.75°, respectively. These are real geometric gains; tiny pores, individual hairs, lashes and some seam details are observed colour, not independently verified geometry. Some finger, hair and thin-boundary artifacts remain. The original source has 8K texture; the 9216 × 7680 atlas resamples observed views, not newly measured source information. Material roughness/metalness remain assumed, not measured, and the exported mesh is unrigged.

![R29 three regions: original scan, R28 and R29](R29-detail.jpg)

![Six unseen directions: original scan, R28 and R29](R29-six-views.jpg)

## Honest comparison and next gate

A separate, earlier matched one-image case (HSRD-100 HSR0027, a scan-rendered image) produced 64.37% silhouette IoU with WORLDIFACT R10 versus 72.03% with open-source TripoSR. R10 showed visibly poorer anatomy. R28/R29 use measured multiview depth and must **not** be compared directly against those one-image scores or marketed as beating commercial Meshy/Tripo models. The next meaningful gate is the same geometry and appearance quality on new people and on one true camera photograph, with independently assessed unseen views, including hair, fingers and fine edges. No production deployment or subscription change is part of this report.

Detailed per-view and macro values and export SHA-256 hashes: [metrics.json](metrics.json).

R28 GLB SHA-256: `644c5736ac6112e34bbfc8e8704112650e9b941d69e1afbc64328135050c38bd`

R29 GLB SHA-256: `51768ab2350880c8ac7bbd87569c31e993e6faa36201a1755a67b21796a587db`

## Attribution

Reference: **Digital Reality Lab**, [HSRD-100 / HumanScanRepository](https://huggingface.co/datasets/digitalrealitylab/HSRD-100), [dataset description](https://www.digitalrealitylab.com/blog/hsrd-100/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). HSR0015-Body-009. Changes: coordinate normalization, calibrated synthetic views and depth, reconstruction, atlas sampling and comparison renders. Derivative reference renders are attributed under CC BY 4.0. No raw photos, source scan archive, model weights, API secrets, personal contact details or live deployment credentials are part of the report.

## Podsumowanie po polsku

R28 i R29 pokazują rzeczywisty postęp rekonstrukcji geometrii człowieka z wielu skalibrowanych obrazów i informacji o głębokości. Najpierw odtwarzamy bryłę, następnie wygląd skóry, włosów i ubrań. R29 zawiera atlas 9216 × 7680 i ponad 703 tys. trójkątów. Wyniki są zachęcające, ale nie dowodzą jeszcze przewagi nad konkurencyjnymi generatorami z jednego zdjęcia. Dalsze prace będą weryfikowane na niezależnych danych.


## R30–R32: learned geometry refinement and generalization

R30 trains a WORLDIFACT residual correction network (1,665 trainable parameters, 300 AdamW steps, 596,611 valid vertex samples from HSR0015 and HSR0023). Training labels use additional calibrated depth views of those two identities; inference uses only the input depth measurements and reconstructed mesh. This is not a full generative-model training run. The initial training loss fell from 0.185035 to 0.037135 (mini-batch smooth L1). No paid GPU was used in this experiment.

HSR0027 was excluded from the R30 training. R30 slightly improves depth error but reduces thin-feature recall; the candidate was rejected. A silhouette-protection rule (R31) freezes the learned weights and suppresses displacements near measured silhouettes. It was developed on HSR0027, so its result there is a development ablation, not an independent validation. The rule was then frozen and evaluated on HSR0040, which was excluded from R30 training and R31 development (R32). HSR0040 had been used in a previous unrelated raw-photo calibration investigation; this is a new multi-view evaluation, not a claim of a never-seen-before dataset.

| Identity / candidate | Silhouette IoU | Thin recall | Depth MAE (normalized) | RGB MAE |
|---|---:|---:|---:|---:|
| HSR0027 / R29 | 96.0008% | 78.7404% | 0.00303966 | 0.05091748 |
| HSR0027 / R30 | 96.0292% | 76.9187% | 0.00297647 | 0.05095473 |
| HSR0027 / R31 guarded | 96.0156% | 78.6811% | 0.00298647 | 0.05080345 |
| HSR0040 / R29 | 99.0550% | 87.3201% | 0.00140441 | 0.03285819 |
| HSR0040 / R32 frozen R31 | 99.0729% | 87.2792% | 0.00134567 | 0.03271713 |

R32 reduces mean depth error by 4.18%, background false positives by 16.93%, and RGB error by 0.43%, with a very small thin-recall regression (0.041 percentage points). The output has 757,660 triangles, 63,949,432 bytes, SHA-256 `1fc3fdd787b86a468e497a60bd44a776f2eb47441a1d8102ef104786b2f5c8c0`. R31 is a research candidate, not a released generator. The data are calibrated views and depth maps rendered from licensed scans. One photograph alone is not an equivalent input, and the prior one-image benchmark remains a failure relative to TripoSR. No commercial comparative superiority is claimed.

![Third identity: reference / R29 / R30](R30-heldout.jpg)

![Fourth identity: reference / R29 / R32](R32-fourth-identity.jpg)

Additional sources: Digital Reality Lab HSRD-100 HSR0023-Body-017, HSR0027-Body-004 and HSR0040-Body-004, CC BY 4.0 as attributed above. Per-view data and hashes: [R30-R32-metrics.json](R30-R32-metrics.json).
