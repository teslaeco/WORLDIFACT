# Read-only GLB preflight

Run with Python 3.10+, NumPy and Pillow. No Blender, network access, GPU, Oracle or provider credentials are needed. Inputs are never rewritten; report destinations must stay outside the catalog source directory.

```bash
python audit_glb_assets.py --catalog ../publication/site/catalog.json --json glb-audit.json --markdown REPORT.md
python -m unittest -v test_audit_glb_assets.py
```

Exit 0 means no measured structural errors; exit 2 means at least one asset failed. Warnings require review and do not establish an engine import failure. The CLI intentionally does not repair, unwrap, decimate, resize, bake, upload or publish anything.

The audit decodes every image, validates every core accessor and embedded buffer range, checks POSITION/NORMAL numeric values, traces material slots to their effective UV channels including KHR_texture_transform overrides, detects collapsed sampled UV triangles, and checks skin joint references, inverse-bind matrices and all weight sets. Results include decoded image dimensions and hashes, material slots, primitive IDs and source GLB hashes. External image/buffer references and unsupported required extensions fail explicitly.

Current fixtures cover valid skinning and normalized byte weights, missing/overridden UV channels, singular texture transforms, collapsed UV, nonfinite weights, zero normals, invalid joint/triangle indices, external images, path escape and refusal to write reports inside the source folder. These tests are not Unreal execution evidence.

The importer must generate tangents for normal-mapped primitives lacking TANGENT. BLEND alpha and material extensions need renderer-specific review. Dimensions do not establish texture fidelity; a 4K map is not proof of photographic detail. The report does not verify deformation, self-intersections, UV overlap suitability, microdetail appearance, shader equivalence or gameplay. It is not a complete Khronos glTF conformance validator.

`collapsed-uv-details.json` contains exact affected triangle/vertex/accessor IDs and vertices shared with healthy triangles, bound to source hashes. A repair must preserve healthy UV and expanded POSITION/NORMAL/material corner data; indexed vertex count can increase only for necessary UV seam splits. Production artifacts stay unchanged until a separately rendered candidate is reviewed.

Repository test command (from the checkout root): `python -m unittest discover -s tests/unreal_test -p "test_audit_glb_assets.py" -v`.
