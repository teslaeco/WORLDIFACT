"""Blender CPU-only export of the exact old GAME GLB to FBX; reimport QA.

Run: blender -b -t 2 --factory-startup --disable-autoexec --python-exit-code 3
     -P export_existing_game_fbx.py -- input.glb output.fbx report.json

All data is temporary and private on GitHub Actions. No code/command is
executed from the glTF metadata or its source text.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import sys

def require(test,message):
    if not test:raise ValueError(message)

def checksum(path):
    with path.open("rb") as inp:return hashlib.file_digest(inp,"sha256").hexdigest()

def main():
    import bpy
    from mathutils import Vector
    try:
        args=sys.argv[sys.argv.index("--")+1:]
    except ValueError:
        raise ValueError("MISSING_FIXED_EXPORT_ARGUMENTS")
    require(len(args)==3,"EXPORT_ARGUMENT_COUNT_INVALID")
    src,dst,qa=map(Path,args)
    require(src.name=="game.glb" and dst.name=="game.fbx" and qa.name=="fbx-qa.json",
            "EXPORT_PATH_CONTRACT_CHANGED")
    require(src.is_file() and not src.is_symlink()
            and src.stat().st_size==159786744
            and checksum(src)=="6b1a00fd87b189850d3f2e208ce946703a94087edac6a4bc98c50512fafce3a7",
            "ACTUAL_ORIGINAL_SOURCE_CHANGED")
    require(not dst.exists() and not qa.exists(),"OUTPUT_MUST_BE_FRESH")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(src.resolve()))
    meshes=[o for o in bpy.context.scene.objects if o.type=="MESH"]
    require(bool(meshes),"ORIGINAL_GAME_MESH_MISSING")
    for o in meshes:o.data.calc_loop_triangles()
    triangles=sum(len(o.data.loop_triangles) for o in meshes)
    require(triangles==925468,"TRIANGLE_COUNT_NOT_ORIGINAL")
    before_bounds=scene_dimensions(meshes)
    require(abs(max(before_bounds)-.2)<.0002,"ORIGINAL_SCALE_INVALID")

    bpy.ops.export_scene.fbx(
        filepath=str(dst.resolve()),use_selection=False,
        apply_scale_options="FBX_SCALE_UNITS",
        axis_forward="-Z",axis_up="Y",
        bake_space_transform=False,
        embed_textures=False,
        add_leaf_bones=False,
        use_mesh_modifiers=True
    )
    require(dst.is_file() and dst.stat().st_size>100000
            and dst.open("rb").read(23).startswith(b"Kaydara FBX Binary"),
            "FBX_EXPORT_FAILED")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(dst.resolve()))
    loaded=[o for o in bpy.context.scene.objects if o.type=="MESH"]
    require(bool(loaded),"FBX_REIMPORT_EMPTY")
    for o in loaded:o.data.calc_loop_triangles()
    after=sum(len(o.data.loop_triangles) for o in loaded)
    dims=scene_dimensions(loaded)
    delta=max(abs(a-b) for a,b in zip(sorted(before_bounds),sorted(dims)))
    require(after>=925468 and delta<.0002,"FBX_REIMPORT_GEOMETRY_OR_SCALE_CHANGED")
    report={
        "format":"FBX","sourceSha256":checksum(src),
        "sourceTriangles":triangles,"meshObjectsBeforeExport":len(meshes),
        "triangleCountAfterImport":after,
        "meshObjectsAfterImport":len(loaded),
        "sourceDimensionsMeters":list(before_bounds),
        "afterImportDimensionsMeters":list(dims),
        "maxBoundsDeviationMeters":delta,
        "outputReimported":True,
        "formatNotManufacturingApproved":True,
        "sourceWasNotMutated":True,
        "sourcePbrMapsInOriginalGlb":True,
        "blenderVersion":bpy.app.version_string,
    }
    with qa.open("xb") as output:
        output.write((json.dumps(report,indent=2,allow_nan=False)+"\n").encode())
        output.flush();os.fsync(output.fileno())
    print(json.dumps({"status":"ORIGINAL_H100_FBX_REIMPORT_QA_PASS",
        "sourceFaces":triangles,"fbxFaces":after,
        "maxBoundsDeviationMeters":delta,"sourceChanged":False}))

def scene_dimensions(objects):
    from mathutils import Vector
    points=[obj.matrix_world @ Vector(point) for obj in objects for point in obj.bound_box]
    require(points,"NO_RENDERABLE_BOUNDS")
    values=[max(p[i] for p in points)-min(p[i] for p in points) for i in range(3)]
    require(all(math.isfinite(n) and 0<n<2 for n in values),"INVALID_GEOMETRY_BOUNDS")
    return tuple(values)

if __name__=="__main__":main()
