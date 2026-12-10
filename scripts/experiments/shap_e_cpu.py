"""Generate one local CPU Shap-E study output using preverified, pinned upstream checkouts."""
import argparse
import gc
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

SHAPE_REV = '50131012ee11c9d2617f3886c10f000d3c7a3b43'
CLIP_REV = 'd05afc436d78f1c48dc0dbf8e5980a9d471f35f6'
CLIP_WEIGHTS = 'b8cca3fd41ae0c99ba7e8951adf17d267cdb84cd88be6f7c2e0eca1737a03836'
STEPS = 32
SEED = 42


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def bake_mesh(decoded, output):
    import numpy as np
    import trimesh
    import xatlas
    from PIL import Image
    from scipy.ndimage import distance_transform_edt
    from trimesh.visual.material import PBRMaterial
    from trimesh.visual.texture import TextureVisuals

    if len(decoded.faces) < 100 or not decoded.has_vertex_colors():
        raise ValueError('The decoder did not produce a colored mesh')
    # The neural field is Z-up. glTF uses Y-up.
    vertices = np.asarray(decoded.verts)[:, [0, 2, 1]].copy()
    vertices[:, 2] *= -1
    faces = np.array(decoded.faces, dtype=np.uint32)
    rgb = np.stack([decoded.vertex_channels[key] for key in 'RGB'], axis=1)
    if not np.isfinite(vertices).all() or not np.isfinite(rgb).all():
        raise ValueError('Non-finite mesh output')
    atlas = xatlas.Atlas()
    atlas.add_mesh(vertices, faces)
    options = xatlas.PackOptions()
    options.resolution = 1024
    options.padding = 3
    atlas.generate(pack_options=options)
    mapping, indices, uv = atlas[0]
    width, height = atlas.width, atlas.height
    image = np.zeros((height, width, 3), dtype=np.float32)
    filled = np.zeros((height, width), dtype=bool)
    pixels = uv * [width, height] - 0.5
    colors = np.clip(rgb[mapping], 0, 1)
    for tri in indices:
        a, b, c = pixels[tri]
        x0, y0 = np.maximum(0, np.ceil(np.min(pixels[tri], axis=0)).astype(int))
        x1, y1 = np.minimum([width-1, height-1], np.floor(np.max(pixels[tri], axis=0)).astype(int))
        if x1 < x0 or y1 < y0:
            continue
        dy1, dx1 = (b-a)[::-1]
        dy2, dx2 = (c-a)[::-1]
        det = dx1 * dy2 - dy1 * dx2
        if abs(det) < 1e-10:
            continue
        y, x = np.mgrid[y0:y1+1, x0:x1+1]
        u = ((x-a[0])*dy2 - (y-a[1])*dx2) / det
        v = (dx1*(y-a[1]) - dy1*(x-a[0])) / det
        mask = (u >= -1e-6) & (v >= -1e-6) & (u+v <= 1+1e-6)
        c0, c1, c2 = colors[tri]
        image[y[mask], x[mask]] = c0 + u[mask, None]*(c1-c0) + v[mask, None]*(c2-c0)
        filled[y[mask], x[mask]] = True
    if not filled.any():
        raise ValueError('The UV atlas covers no texels')
    # Extend colors outside chart boundaries for bilinear filtering. TextureVisuals
    # accepts lower-left UVs, whereas image arrays start at the upper left.
    nearest = distance_transform_edt(~filled, return_distances=False, return_indices=True)
    # The pinned NeRSTFRenderer returns linear RGB on its raw mesh. glTF
    # interprets a baseColorTexture PNG in sRGB. Interpolate in linear light
    # first, then apply the transfer function before converting to eight bits.
    linear = image[nearest[0], nearest[1]][::-1].clip(0, 1)
    srgb = np.where(linear <= 0.0031308, 12.92 * linear, 1.055 * linear**(1 / 2.4) - 0.055)
    texture = Image.fromarray(np.rint(srgb * 255).astype(np.uint8))
    texture.save(output / 'texture.png')
    material = PBRMaterial(name='Shap-E field color',baseColorTexture=texture,metallicFactor=0,roughnessFactor=1)
    mesh = trimesh.Trimesh(vertices=vertices[mapping], faces=indices, process=False,
                           visual=TextureVisuals(uv=uv,material=material))
    (output / 'model.glb').write_bytes(trimesh.exchange.gltf.export_glb(mesh, include_normals=True))
    return {'vertices': len(mapping), 'triangles': len(indices), 'uv_atlas_px': [width, height],
            'texture_source': 'Shap-E linear RGB interpolated on the UV atlas then encoded as sRGB',
            'coordinates': 'unitless model space, rotated from Z-up into glTF Y-up'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['text','image'], required=True)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    source, output = args.input.resolve(), args.output.resolve()
    output.mkdir(parents=True,exist_ok=True)
    if any((output / name).exists() for name in ['model.glb', 'texture.png', 'receipt.json']):
        raise SystemExit('Choose a new output directory')
    work = Path(os.environ['WF_SHAPE_WORKSPACE']).resolve()
    for folder, rev in [('shap-e', SHAPE_REV), ('CLIP', CLIP_REV)]:
        path = work / folder
        actual = subprocess.check_output(['git', '-C', path, 'rev-parse', 'HEAD'], text=True).strip()
        if rev != actual or subprocess.run(['git', '-C', path, 'diff', '--quiet', 'HEAD']).returncode:
            raise SystemExit('Unexpected upstream checkout: ' + folder)
        sys.path.insert(0,str(path))
    os.chdir(work)
    import torch
    from PIL import Image
    from shap_e.models.download import MODEL_PATHS, CONFIG_PATHS, URL_HASHES, load_model, load_config
    from shap_e.diffusion.gaussian_diffusion import diffusion_from_config
    from shap_e.diffusion.sample import sample_latents
    from shap_e.util.notebooks import decode_latent_mesh

    start = time.monotonic()
    name = 'text300M' if args.mode == 'text' else 'image300M'
    cache = work / 'shap_e_model_cache'
    urls = [MODEL_PATHS[name],MODEL_PATHS['transmitter'],CONFIG_PATHS[name],
            CONFIG_PATHS['transmitter'],CONFIG_PATHS['diffusion']]
    expected = {url.rsplit('/',1)[1]: URL_HASHES[url] for url in urls}
    expected['ViT-L-14.pt'] = CLIP_WEIGHTS
    for filename, sha in expected.items():
        if digest(cache / filename) != sha:
            raise SystemExit('Unexpected weights or configuration: ' + filename)
    torch.set_num_threads(3)
    torch.manual_seed(SEED)
    device = torch.device('cpu')
    kwargs = {}
    if args.mode == 'text':
        # The supplied study brief repeats the same description in Polish.
        kwargs['texts'] = [source.read_text().strip().split('\n\n')[0]]
    else:
        with Image.open(source) as image:
            kwargs['images'] = [image.convert('RGB')]
    guide = 15.0 if args.mode == 'text' else 3.0
    print('Loading',name,flush=True)
    model = load_model(name,device=device,cache_dir=str(cache))
    diffusion = diffusion_from_config(load_config('diffusion',cache_dir=str(cache)))
    with torch.inference_mode():
        print('Sampling',name,flush=True)
        latents = sample_latents(batch_size=1, model=model, diffusion=diffusion, model_kwargs=kwargs,
                                 guidance_scale=guide,clip_denoised=True,use_fp16=False,use_karras=True,
                                 karras_steps=STEPS,sigma_min=1e-3,sigma_max=160,s_churn=0,device=device,progress=True)
        del model
        gc.collect()
        print('Decoding the sampled field',flush=True)
        transmitter = load_model('transmitter',device=device,cache_dir=str(cache))
        # Field evaluation cost scales with the cube of the extraction resolution.
        transmitter.renderer.grid_size = 64
        mesh = decode_latent_mesh(transmitter, latents[0]).tri_mesh()
        del transmitter
    print('Baking field colors and writing the GLB', flush=True)
    geometry = bake_mesh(mesh,output)
    receipt = {'job_id': os.environ.get('STUDIO_SHAPE_JOB_ID') or str(uuid4()), 'mode': args.mode,
               'input_sha256': digest(source), 'model': 'OpenAI Shap-E ' + name, 'source_revision': SHAPE_REV,
               'clip_revision':CLIP_REV,'weights_and_configs':expected,'seed':SEED,'karras_steps':STEPS,
               'guidance_scale':guide,'mesh_grid':64,'runtime':'CPU / '+torch.__version__,
               'elapsed_seconds':round(time.monotonic()-start,2),**geometry,
               'glb_sha256':digest(output/'model.glb'),'texture_sha256':digest(output/'texture.png')}
    if args.mode == 'text':
        receipt['conditioning_text'] = kwargs['texts'][0]
    (output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(receipt['job_id'],receipt['glb_sha256'],flush=True)


if __name__ == '__main__':
    main()
