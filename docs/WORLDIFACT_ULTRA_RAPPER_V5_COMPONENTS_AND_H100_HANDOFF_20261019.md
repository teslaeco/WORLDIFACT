# WORLDIFACT ULTRA — verified rapper V5 components, shared PBR and actual H100 go/no-go

**Updated:** 2026-10-19. The owner explicitly approved one bounded paid H100 pilot; see the owner authorization comment on PR #402. **No paid provider call, R2 owner-rapper upload, GitHub merge or WORLDIFACT deployment was performed in this change.**

## New local reconstruction (generated in ChatGPT's working container, not GitHub/R2)

| Artifact | Actual verified data |
|---|---|
| `WORLDIFACT_Rapper_V5_ComponentSculpt.glb` | 746 geometries, 777,624 triangles, SHA256 `4fddc6f651882c7b7bfbc7b7196b792f7aadcd99151603334742a96f61c26cfc`, 10,019,864 bytes |
| `WORLDIFACT_Rapper_V5_SeparatedMeshes_SharedPBR8K_Verified.glb` | 746 separate meshes, 23 PBR material roles, 10 genuinely shared texture sets, 30 embedded JPEG PBR images, 777,624 triangles, UV0 and vertex normals for every mesh. SHA256 `5ec4999119621d55edcb9437e206c8c753f8b6d78ec53bdbb937c4f71705d423`, 305,746,660 bytes |
| `WORLDIFACT_Rapper_V5_SeparatedMeshes_SharedPBR4K_Preview_Verified.glb` | Same geometry with downscaled preview maps, SHA256 `e692e0596397ca9cc8155eb1cb26109b02d1137b6e2452007ff7161162d91117`, 90,327,272 bytes |

**Actual texture resolutions:** 8K for sandstone/head and hoodie; 4K for denim, cap twill, green suede, cream leather and gold; 2K for eyes/sclera/black parts. Each texture set has separate baseColor, tangent-space normal and metallicRoughness image. All materials share images by role; no per-mesh duplicate textures. This is true *encoded dimension*, not proof of 8K source information. All high-frequency material detail is **procedurally synthesized**. Four real VTK renders show the same geometry front, 3/4, side and back; they still differ visibly from the original stylized hyperrealistic character and require skilled sculpting/neural reconstruction.

**Critical regression fixed:** the earlier three-map '8K' atlas's baseColor JPEG was essentially uniform RGB(250,250,250); it relied on mesh vertex colors and gave weak visual detail. The new material maps have distinct actual colored material surfaces. The first new V5 export also lacked glTF `NORMAL` attributes; all 746 normals were rebuilt from indexed geometry and added to the final verified files. The final GLB's 30 image MIME/encoded sizes, 746 indexed primitives, UV, PBR bindings, and normals have been parsed and verified.

Original owner input is **two original images and four uncalibrated crops** in `WORLDIFACT_RAPPER_H100_HANDOFF_20261019(1).zip`, SHA256 `6afb2e2b525ed13912b88ed987492bbb9f26a0309cee50e08043cef04f3dce74`. Do not place the original images or raw ZIP into this public GitHub repo. Source hashes of the six original/private image files are already pinned by `tools/ultra_rapper/verify_package.py` in this PR.

## H100 operator instructions

1. Obtain exact private V5 source reference bytes from the owner-controlled upload and perform independent SHA256 verification; do **not** use the unrelated robot H100 V2 R2 ZIP as a replacement.
2. From GitHub **protected Production** environment perform GET-only Runpod inventory/price/secret-name check and exact-storage identity check. Existing provider may have a network disk, but **its presence and capacity are not established** by this repository. The Oct 19 GET-only audit saw **zero Runpod network volumes** at that time. Do not confuse permanent Cloudflare R2 storage with paid Runpod network volumes.
3. Prefer single native H100 SXM/80GB worker with a tested SM90 image/weights/rasterizer, one fresh account-bound job UUID, available disk; reserve per-run dollar/time budget capped at **$6**. No resource creation when source/auth/model-license/paid dispatch receipts are unknown. No repeated ambiguous provider POSTs.
4. Four-view genuine reconstruction or expert component sculpt with separately modeled facial eye sockets, separate amber glossy eyes, cap brim, hoodie fabric/hood, individual metal links, detailed watch, pant cargos and two proper high-detail sneakers. **Do not re-project the flat 2D photos onto the old visual-hull GLB.**
5. Persist raw latents, geometry source, refined game GLB, 30+ real PBR maps, BLEND/FBX/OBJ, quality reports and 4-view PBR/clay renders with SHA256 into private Cloudflare R2 or a verified existing owner persistent volume; independent readback **before** GPU release. Ephemeral scratch alone is insufficient.
6. After human acceptance, publish authenticated private account preview in WORLDIFACT and report the actual URL and file hash. Keep the PR source branch independent of production. Make no changes to users' credit ledger or old signed jobs without a separate independently reconciled receipt.

**State at time of commit:** New V5 model + PBR prototype are real files in local container only, not a neural H100 completion and not a deployed WORLDIFACT model. GitHub credentialed calls through this current connector cannot dispatch the protected Runpod Actions job. Recording owner authorization in a PR comment does not change OAuth scopes or protected environment policy.
