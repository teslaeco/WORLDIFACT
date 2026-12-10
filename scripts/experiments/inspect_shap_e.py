"""Independently import the Shap-E study exports and reproduce their Blender QA."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

import bpy
from mathutils import Vector
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont


GALLERY = Path(__file__).resolve().parents[2] / 'public/experiments/lighthouse'
MODES = {'reference': 'Authored reference', 'text': 'Text input · Shap-E', 'image': 'Image input · Shap-E'}
VIEWS = {
    'front': ('Front (−Y)', (0, -1, 0)),
    'side': ('Side (+X)', (1, 0, 0)),
    'rear': ('Rear (+Y)', (0, 1, 0)),
    'oblique': ('Three-quarter', (1.65, -2.15, 1)),
}
SHEET = 'shap-e-blender-comparison.webp'
REPORT = 'shap-e-blender-inspection.json'


# These human review notes apply to the two observed files only.
VISUAL_OBSERVATIONS = {
    'fce6ac3488abb90645b1c04429fb3cad8451d21e109beb547898e433c52dfb5f': (
        'The text result shows a short tapered white spike with a red tip. A broad thin disk '
        'dominates the three-quarter view and a red mass projects under the base in the axial '
        'views. The cottage, tower belts, balcony and distinct rocks in the brief are '
        'unresolved. Small detached flecks are visible.'
    ),
    'a25eeba80ad85ee8c1a2c09d416366a4ab9b60b96aff4503d7bd3d0caa3ae830': (
        'Across four views the broad pale tower, red cap and dark gallery band read as a '
        'lighthouse. The image result places red stripes close to the top, shifts the tower '
        'across the island and reduces the gabled keeper’s cottage to a low adjoining red '
        'mass. The oblique view shows a flat, nearly square slab with a ragged perimeter. '
        'Individual windows, railings and rocks in the authored reference are indistinct.'
    ),
}
REPORT_METHOD = {
    'render': (
        'Cycles CPU, six samples per pixel, 416 × 416 transparent orthographic renders before '
        'compositing. Each camera looks at its model’s bounding-box center. Views use Blender '
        'directions (0,−1,0), (+1,0,0), (0,+1,0) and (+1.65,−2.15,+1). The camera scale is '
        '1.05 times the bounding-box diagonal.'
    ),
    'scale': (
        'World-axis bounding-box extents in Blender units after glTF Y-up conversion. Models '
        'have no calibrated physical scale.'
    ),
    'method': {
        'topology': (
            'Count unique vertices sharing exactly equal world-space coordinates, uniting UV '
            'and normal seams for edge incidence and connected components. Degenerate '
            'triangles have repeated indices or a geometric cross-product magnitude no '
            'greater than 1e-12. Self-intersections and 3D-print suitability were outside the '
            'measurement.'
        ),
        'materials': (
            'Decode the base-color PNG embedded in the GLB and compare its RGB pixels and '
            'dimensions with the separately downloaded PNG. Check UVs, per-vertex normal '
            'lengths, face winding versus average vertex normals and UV triangle areas from '
            'original GLB accessors.'
        ),
        'fill': (
            'Pixels with alpha ≥128 form the silhouette. For each of the four views, mask '
            'fill is foreground pixels divided by the area of its tight bounding rectangle.'
        ),
        'silhouette_iou': (
            'For front and side views, crop the reference and result silhouettes to their '
            'bounds, resize each to 256 px high with nearest-neighbor sampling and unchanged '
            'aspect ratio, then center horizontally. Divide intersection by union. No '
            'rotation, reflection or search for a better pose. This measures outline '
            'agreement at two fixed orientations for one sample per mode. It omits surface '
            'color and real-world scale.'
        ),
    },
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def unpack_glb(raw):
    magic, version, length, json_length, kind = struct.unpack_from('<4sIII4s', raw)
    assert (magic, version, length, kind) == (b'glTF', 2, len(raw), b'JSON'), 'Invalid GLB header'
    document = json.loads(raw[20:20 + json_length])
    binary = 20 + json_length
    assert raw[binary + 4:binary + 8] == b'BIN\x00', 'GLB has no embedded binary chunk'
    return document, memoryview(raw)[binary + 8:]


def accessor(document, binary, index):
    entry = document['accessors'][index]
    view = document['bufferViews'][entry['bufferView']]
    dtype = np.dtype({5121: 'u1', 5123: '<u2', 5125: '<u4', 5126: '<f4'}[entry['componentType']])
    width = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}[entry['type']]
    stride = view.get('byteStride', width * dtype.itemsize)
    return np.ndarray((entry['count'], width), dtype, buffer=binary,
                      offset=view.get('byteOffset', 0) + entry.get('byteOffset', 0),
                      strides=(stride, dtype.itemsize))


def surface_checks(triangles, positions, normals, uv):
    points = positions[triangles]
    geometric = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    area = np.linalg.norm(geometric, axis=1)
    average = np.mean(normals[triangles], axis=1)
    lengths = np.linalg.norm(average, axis=1)
    valid = (area > 1e-12) & (lengths > 1e-12)
    cosine = (geometric[valid] * average[valid]).sum(axis=1) / (area[valid] * lengths[valid])
    angles = np.degrees(np.arccos(np.clip(cosine, -1, 1)))
    tex = uv[triangles]
    u, v = tex[:, 1] - tex[:, 0], tex[:, 2] - tex[:, 0]
    collapsed = np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]) <= 1e-14
    return {
        'triangles_with_nonzero_uv_area_above_twice_area_1e_14': int((~collapsed).sum()),
        'percent_surface_area_with_collapsed_uvs_at_tolerance': round(float(100 * area[collapsed].sum() / area.sum()), 6),
        'triangles_with_geometric_and_average_vertex_normals': int(valid.sum()),
        'mean_face_vertex_normal_angle_degrees': round(float(angles.mean()), 2),
        'median_face_vertex_normal_angle_degrees': round(float(np.median(angles)), 2),
        'triangles_with_face_vs_mean_vertex_normal_opposed': int((cosine < 0).sum()),
        'percent_surface_area_with_face_vs_mean_vertex_normal_opposed': round(float(100 * area[valid][cosine < 0].sum() / area.sum()), 4),
    }


def material_checks(raw, png):
    document, binary = unpack_glb(raw)
    primitive, = [p for mesh in document['meshes'] for p in mesh['primitives']]
    material = document['materials'][primitive['material']]
    tex_index = material['pbrMetallicRoughness']['baseColorTexture']['index']
    entry = document['images'][document['textures'][tex_index]['source']]
    view = document['bufferViews'][entry['bufferView']]
    start = view.get('byteOffset', 0)
    embedded = binary[start:start + view['byteLength']]
    with Image.open(io.BytesIO(embedded)) as packed, Image.open(io.BytesIO(png)) as standalone:
        identical = packed.size == standalone.size and packed.convert('RGB').tobytes() == standalone.convert('RGB').tobytes()
        assert identical, 'Downloaded PNG differs from embedded texture'
        size = list(packed.size)
    attrs = primitive['attributes']
    positions, normals, uv = [accessor(document, binary, attrs[name]).astype('f8')
                              for name in ('POSITION', 'NORMAL', 'TEXCOORD_0')]
    assert np.isfinite(uv).all() and np.isfinite(normals).all()
    lengths = np.linalg.norm(normals, axis=1)
    triangles = accessor(document, binary, primitive['indices']).reshape(-1, 3)
    return {
        'uv_coordinate_range': [round(float(uv.min()), 6), round(float(uv.max()), 6)],
        'normal_length_range': [round(float(lengths.min()), 5), round(float(lengths.max()), 5)],
        'embedded_base_color_texture': {
            'dimensions_px': size, 'embedded_mime': entry['mimeType'], 'matches_downloaded_png_pixels': identical,
            'texture_png_sha256': digest(png), 'embedded_bytes_sha256': digest(embedded),
        },
        'has_normal_map': 'normalTexture' in material,
    }, surface_checks(triangles, positions, normals, uv)


def import_scene(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert 'FINISHED' in bpy.ops.import_scene.gltf(filepath=str(path))
    objects = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    positions = [obj.matrix_world @ vertex.co for obj in objects for vertex in obj.data.vertices]
    assert positions and np.isfinite(positions).all()
    low = Vector(min(point[axis] for point in positions) for axis in range(3))
    high = Vector(max(point[axis] for point in positions) for axis in range(3))
    return objects, low, high


def topology(objects, spans):
    coordinates = {}
    parent = []
    edges = Counter()
    vertices = faces = flat = 0

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for obj in objects:
        data = obj.data
        data.calc_loop_triangles()
        points = [obj.matrix_world @ vertex.co for vertex in data.vertices]
        local = []
        for point in points:
            coord = tuple(point)
            if coord not in coordinates:
                coordinates[coord] = len(parent)
                parent.append(len(parent))
            local.append(coordinates[coord])
        vertices += len(points)
        for tri in data.loop_triangles:
            faces += 1
            u, v, w = tri.vertices
            a, b, c = local[u], local[v], local[w]
            if len({a, b, c}) < 3 or (points[v] - points[u]).cross(points[w] - points[u]).length <= 1e-12:
                flat += 1
            for x, y in ((a, b), (b, c), (c, a)):
                parent[root(y)] = root(x)
                edges[tuple(sorted((x, y)))] += 1
    return {
        'mesh_objects': len(objects), 'vertices_after_blender_import': vertices,
        'triangles': faces, 'dimensions_blender_units': [round(v, 5) for v in spans],
        'finite_coordinates': True, 'exact_position_welded_vertices': len(coordinates),
        'exact_position_connected_components': len({root(i) for i in range(len(parent))}),
        'boundary_edges_after_position_weld': sum(n == 1 for n in edges.values()),
        'edges_with_more_than_two_faces_after_position_weld': sum(n > 2 for n in edges.values()),
        'degenerate_triangles_area_tolerance_1e_12_twice_area': flat,
    }


def render_views(low, high, folder):
    center, diag = (low + high) * .5, (high - low).length
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 6
    scene.cycles.use_denoising = False
    scene.view_layers[0].cycles.use_denoising = False
    scene.render.resolution_x = scene.render.resolution_y = 416
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.world = bpy.data.worlds.new('Studio')
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes.get('Background')
    sky.inputs[0].default_value = (.48, .48, .48, 1)
    sky.inputs[1].default_value = 1.2
    for position, power, size in (((1.7, -2.7, 3.8), 80, 2.4), ((-2.5, 0.6, 2.0), 60, 3.0)):
        light = bpy.data.lights.new('Area', 'AREA')
        light.energy = power * diag * diag
        light.shape = 'DISK'
        light.size = size * diag
        obj = bpy.data.objects.new('Area', light)
        scene.collection.objects.link(obj)
        obj.location = center + Vector(position) * diag
        obj.rotation_euler = (center - obj.location).to_track_quat('-Z', 'Y').to_euler()
    data = bpy.data.cameras.new('Review camera')
    camera = bpy.data.objects.new('Review camera', data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    data.type = 'ORTHO'
    data.ortho_scale, data.clip_start, data.clip_end = diag * 1.05, diag / 10000, diag * 15
    folder.mkdir()
    masks = {}
    for key, (_, direction) in VIEWS.items():
        camera.location = center + Vector(direction).normalized() * diag * 3
        camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()
        path = folder / (key + '.png')
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        with Image.open(path) as frame:
            masks[key] = frame.getchannel('A').point(lambda alpha: 255 if alpha >= 128 else 0)
    return masks


def mask_fill(mask):
    left, top, right, bottom = mask.getbbox()
    w, h = right - left, bottom - top
    return {'bounding_box_px': [w, h], 'mask_fill_percent_of_bounding_box': round(mask.histogram()[255] * 100 / (w * h), 2)}


def silhouette_iou(mask, reference):
    resized = []
    for source in (mask, reference):
        crop = source.crop(source.getbbox())
        resized.append(crop.resize((max(1, round(crop.width * 256 / crop.height)), 256), Image.Resampling.NEAREST))
    width = max(m.width for m in resized)
    canvases = []
    for m in resized:
        aligned = Image.new('L', (width, 256), 0)
        aligned.paste(m, ((width - m.width) // 2, 0))
        canvases.append(aligned)
    return round(100 * ImageChops.darker(*canvases).histogram()[255] / ImageChops.lighter(*canvases).histogram()[255], 2)


def comparison(work, destination, font):
    pad, tile, caption, top, heading = 12, 267, 43, 20, 34
    width = 2 * pad + 4 * tile + 3 * pad
    height = top + heading + len(MODES) * (tile + caption) + pad
    sheet = Image.new('RGB', (width, height), '#f8f6f0')
    draw = ImageDraw.Draw(sheet)
    large = ImageFont.truetype(font, 23)
    small = ImageFont.truetype(font, 18)
    for i, (name, _) in enumerate(VIEWS.values()):
        draw.text((pad + i * (tile + pad), top), name, fill='#304343', font=small)
    for row, (mode, title) in enumerate(MODES.items()):
        y = top + heading + row * (tile + caption)
        draw.text((pad, y + 3), title, font=large, fill='#132829')
        for col, key in enumerate(VIEWS):
            with Image.open(work / mode / (key + '.png')) as frame:
                cut = frame.convert('RGBA').crop((26, 26, 390, 390))
            cut.thumbnail((tile, tile), Image.Resampling.LANCZOS)
            swatch = Image.new('RGBA', (tile, tile), '#d9dfdf')
            swatch.alpha_composite(cut)
            sheet.paste(swatch.convert('RGB'), (pad + col * (tile + pad), y + caption))
    sheet.save(destination, format='WEBP', method=6, quality=92)


def inspect_result(mode, site, workspace, reference_masks):
    source = site / 'shap-e' / mode
    receipt, job = read_json(source / 'receipt.json'), read_json(source / 'job.json')
    path = source / 'model.glb'
    raw, png = path.read_bytes(), (source / 'texture.png').read_bytes()
    model_hash = digest(raw)
    conditioning = site / 'inputs' / ('prompt.txt' if mode == 'text' else 'reference.png')
    assert mode == job['mode'] == receipt['mode'] and job['state'] == 'completed'
    assert job['id'] == receipt['job_id'], 'Published job ID differs from receipt'
    assert digest(conditioning.read_bytes()) == receipt['input_sha256'], 'Conditioning input hash mismatch'
    assert model_hash == receipt['glb_sha256'] == job['sha256']['model.glb'], 'GLB hash mismatch'
    assert digest(png) == receipt['texture_sha256'] == job['sha256']['texture.png'], 'Texture hash mismatch'
    assert digest((source / 'receipt.json').read_bytes()) == job['sha256']['receipt.json'], 'Receipt hash mismatch'
    objects, low, high = import_scene(path)
    material, face_checks = material_checks(raw, png)
    masks = render_views(low, high, workspace / mode)
    return {
        'mode': mode, 'job_id': job['id'], 'model': receipt['model'],
        'conditioning_input': conditioning.name, 'input_sha256': receipt['input_sha256'],
        'karras_steps': receipt['karras_steps'], 'elapsed_seconds_from_job_receipt': receipt['elapsed_seconds'],
        'glb': f'../shap-e/{mode}/model.glb', 'glb_sha256': model_hash, 'bytes': len(raw),
        **topology(objects, high - low), **material,
        'views': {view: mask_fill(mask) for view, mask in masks.items()},
        'actual_conditioning': 'First English paragraph of prompt.txt' if mode == 'text' else 'Rendered reference.png',
        'face_and_uv_checks': face_checks,
        'reference_silhouette_iou_percent': {k: silhouette_iou(masks[k], reference_masks[k]) for k in ('front', 'side')},
        'visual_observations': VISUAL_OBSERVATIONS.get(model_hash, 'Visual review pending for this file.'),
    }


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='Directory for the WebP and JSON')
    parser.add_argument('--gallery', type=Path, default=GALLERY, help='Root of the lighthouse study assets')
    parser.add_argument('--report-date', default=datetime.now(timezone.utc).date().isoformat(), help='UTC check date')
    parser.add_argument('--font', default='DejaVuSans.ttf', help='DejaVu Sans TrueType file')
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    reference = args.gallery / 'inputs/reference.glb'
    with TemporaryDirectory() as temporary:
        work = Path(temporary)
        _, low, high = import_scene(reference)
        masks = render_views(low, high, work / 'reference')
        records = [inspect_result(mode, args.gallery, work, masks) for mode in ('text', 'image')]
        comparison(work, args.output / SHEET, args.font)
    report = {
        'checked_utc_date': args.report_date,
        'importer': f'Blender {bpy.app.version_string} glTF 2.0 importer, factory-empty scene per file',
        'comparison': SHEET, 'comparison_sha256': digest((args.output / SHEET).read_bytes()),
        'reference': {'source': '../inputs/reference.glb', 'provenance': 'Authored source scene used only as the labelled comparison row.',
                      'sha256': digest(reference.read_bytes())},
        **REPORT_METHOD, 'results': records,
    }
    target = args.output / REPORT
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f'{report["comparison_sha256"]}  {SHEET}\n{digest(target.read_bytes())}  {REPORT}')


if __name__ == '__main__':
    main()
