"""Offline H100/8K boundaries. Fixtures are not GPU or printable-model evidence."""
import copy
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from contracts import (Rejected,QUALITY_REVISION,H100_PRINT_REVISION,
                       H100_RETIRED_JOB_IDS,validate_job,validate_print_profile,fingerprint)
from engine import (NativeEngine,h100_gpu_evidence,h100_preflight,
                    inference_options,inspect_glb_textures,require_h100_context)
import worldifact_drtk_uv as uv_adapter
from uv_contract import clip_to_pixel,validate_resolution

FIX=json.loads((ROOT/'tests/fixtures/runpod/contract.json').read_text())


def print_profile():
    return {'process':'FDM','material':'PLA','units':'mm','heightMm':200,
            'nozzleMm':.4,'lineWidthMm':.45,'layerHeightMm':.2,'minWallMm':1.8,
            'minFeatureMm':1.2,'clearanceMm':.3,'supportPolicy':'REVIEW_REQUIRED',
            'supplierAccepted':False}


def h100_job():
    job=copy.deepcopy(FIX['job'])
    job['revision']=H100_PRINT_REVISION
    job['settings'].update(resolution=1536,textureSize=8192,targetFaces=1000000)
    job['printProfile']=print_profile()
    job['budget'].update(maxGpuMicroUsd=4000000,rateMicroUsdPerSecond=1331,
                         executionSeconds=1800,coldStartAllowanceSeconds=600,
                         idleSeconds=5,expiresAt=FIX['nowMs']+3600000)
    return job


def enabled_context(job):
    return {'ENABLE_H100_PRINT_EXPERIMENT':'true','WORLDIFACT_H100_PRINT_JOB_ID':job['jobId'],
            'WORLDIFACT_H100_PRINT_SCOPE':job['scope'],
            'WORLDIFACT_H100_PRINT_IMAGE':'ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'b'*64}


def fixture_png(size):
    """Real decoded pixel fixture, deliberately uniform and not native detail."""
    out=io.BytesIO()
    with Image.new('L',(size,size),128) as im:im.save(out,format='PNG')
    return out.getvalue()


def fixture_glb(path,png,mutate=None):
    """A valid one-triangle GLB, embedded UV/image, and two explicit PBR roles."""
    geometry=(struct.pack('<9f',0,0,0,1,0,0,0,1,0)+struct.pack('<3H',0,1,2)+b'\0\0'
              +struct.pack('<6f',0,0,1,0,0,1))
    binary=geometry+png
    doc={'asset':{'version':'2.0','generator':'OFFLINE_H100_TEXTURE_FIXTURE'},
         'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'mesh':0}],
         'buffers':[{'byteLength':len(binary)}],
         'bufferViews':[{'buffer':0,'byteOffset':0,'byteLength':36},
                        {'buffer':0,'byteOffset':36,'byteLength':6},
                        {'buffer':0,'byteOffset':44,'byteLength':24},
                        {'buffer':0,'byteOffset':len(geometry),'byteLength':len(png)}],
         'accessors':[{'bufferView':0,'componentType':5126,'count':3,'type':'VEC3',
                       'min':[0,0,0],'max':[1,1,0]},
                      {'bufferView':1,'componentType':5123,'count':3,'type':'SCALAR'},
                      {'bufferView':2,'componentType':5126,'count':3,'type':'VEC2'}],
         'meshes':[{'primitives':[{'attributes':{'POSITION':0,'TEXCOORD_0':2},
                                   'indices':1,'material':0}]}],
         'materials':[{'pbrMetallicRoughness':{'baseColorTexture':{'index':0},
                                             'metallicRoughnessTexture':{'index':0}}}],
         'textures':[{'source':0}],'images':[{'bufferView':3,'mimeType':'image/png'}]}
    if mutate:mutate(doc)
    encoded=json.dumps(doc,separators=(',',':')).encode()
    encoded+=b' '*((-len(encoded))%4);binary+=b'\0'*((-len(binary))%4)
    path.write_bytes(struct.pack('<III',0x46546c67,2,28+len(encoded)+len(binary))
                     +struct.pack('<II',len(encoded),0x4e4f534a)+encoded
                     +struct.pack('<II',len(binary),0x004e4942)+binary)
    return path


class H100PrintContract(unittest.TestCase):
    def test_old_fingerprint_and_rejected_8k_remain_unchanged(self):
        self.assertEqual(fingerprint(validate_job(FIX['job'],FIX['nowMs'])),FIX['fingerprint'])
        for revision in (FIX['job']['revision'],QUALITY_REVISION):
            job=copy.deepcopy(FIX['job']);job['revision']=revision
            job['settings'].update(resolution=1536,textureSize=8192,targetFaces=1000000)
            with self.assertRaises(Rejected):validate_job(job,FIX['nowMs'])
        legacy=copy.deepcopy(FIX['job']);legacy['printProfile']=print_profile()
        with self.assertRaisesRegex(Rejected,'INVALID_JOB_FIELDS'):validate_job(legacy,FIX['nowMs'])

    def test_new_profile_requires_physical_requirements_and_exact_8k(self):
        self.assertEqual(validate_job(h100_job(),FIX['nowMs']),h100_job())
        bad=h100_job();del bad['printProfile']
        with self.assertRaisesRegex(Rejected,'INVALID_JOB_FIELDS'):validate_job(bad,FIX['nowMs'])
        for field,value in [('textureSize',4096),('textureSize',16384),('resolution',1024),
                            ('targetFaces',999999),('targetFaces',1000001),('targetFaces',True)]:
            with self.subTest(field=field,value=value):
                bad=h100_job();bad['settings'][field]=value
                with self.assertRaises(Rejected):validate_job(bad,FIX['nowMs'])

    def test_old_consumed_job_ids_cannot_be_repurposed(self):
        for job_id in H100_RETIRED_JOB_IDS:
            bad=h100_job();bad['jobId']=job_id
            for kind in ('reference','mask'):
                bad[kind]['key']=f"jobs/{bad['scope']}/{job_id}/{kind}.png"
            with self.assertRaisesRegex(Rejected,'H100_FRESH_JOB_REQUIRED'):validate_job(bad,FIX['nowMs'])

    def test_budget_includes_cold_start_and_idle_and_cannot_expand(self):
        for field,value in [('maxGpuMicroUsd',4000001),('executionSeconds',1801),
                            ('coldStartAllowanceSeconds',601),('idleSeconds',6),
                            ('rateMicroUsdPerSecond',1668),('rateMicroUsdPerSecond',True),
                            ('expiresAt',FIX['nowMs']+3600001)]:
            with self.subTest(field=field):
                bad=h100_job();bad['budget'][field]=value
                with self.assertRaises(Rejected):validate_job(bad,FIX['nowMs'])
        bad=h100_job();bad['budget']['rateMicroUsdPerSecond']=1667
        with self.assertRaisesRegex(Rejected,'GPU_BUDGET_EXCEEDED'):validate_job(bad,FIX['nowMs'])
        bad=h100_job();bad['budget']['expiresAt']=FIX['nowMs']+1800000
        with self.assertRaisesRegex(Rejected,'INSUFFICIENT_JOB_TTL'):validate_job(bad,FIX['nowMs'])

    def test_physical_requirements_reject_units_nonfinite_thin_walls_and_false_approval(self):
        for field,value in [('process','SLA'),('material','UNKNOWN'),('units','m'),
                            ('heightMm',0),('heightMm',float('nan')),('nozzleMm',True),
                            ('lineWidthMm',.2),('lineWidthMm',.8),('layerHeightMm',.4),
                            ('minWallMm',.5),('minFeatureMm',.4),('clearanceMm',0),
                            ('supportPolicy','NO_SUPPORTS_NEEDED'),('supplierAccepted',True)]:
            with self.subTest(field=field,value=value):
                bad=print_profile();bad[field]=value
                with self.assertRaises(Rejected):validate_print_profile(bad)
        profile=print_profile();checked=validate_print_profile(profile);checked['heightMm']=300
        self.assertEqual(profile['heightMm'],200)

    def test_fingerprint_binds_physical_scale_and_reference_bytes(self):
        original=h100_job();changed=h100_job();changed['printProfile']['heightMm']=300
        self.assertNotEqual(fingerprint(original),fingerprint(changed))
        changed=h100_job();changed['printProfile']['clearanceMm']=.4
        self.assertNotEqual(fingerprint(original),fingerprint(changed))
        changed=h100_job();changed['planner']['referenceSha256']='0'*64
        with self.assertRaises(Rejected):validate_job(changed,FIX['nowMs'])

    def test_8k_atlas_does_not_expand_native_geometry_or_text_conditioning(self):
        options=inference_options(h100_job())
        self.assertEqual(options['pipeline_type'],'1536_cascade')
        self.assertEqual(options['max_num_tokens'],65536)
        self.assertNotIn('prompt',options)
        for stage in ('sparse_structure','shape_slat','tex_slat'):
            self.assertEqual(options[stage+'_sampler_params'],{'steps':24})


class H100Startup(unittest.TestCase):
    def test_disabled_or_mismatched_context_never_initializes_weights(self):
        job=h100_job();native=NativeEngine()
        with patch.dict(os.environ,{},clear=True),patch.object(native,'initialize') as initialize:
            with self.assertRaisesRegex(Rejected,'H100_PRINT_EXPERIMENT_DISABLED'):
                native(None,None,job,None,None)
            initialize.assert_not_called()
        for key,value in [('WORLDIFACT_H100_PRINT_JOB_ID','wrong'),
                          ('WORLDIFACT_H100_PRINT_SCOPE','wrong'),
                          ('WORLDIFACT_H100_PRINT_IMAGE','ghcr.io/teslaeco/worldifact-runpod3d:latest')]:
            environment=enabled_context(job);environment[key]=value
            with self.assertRaises(Rejected):require_h100_context(job,environment)

    def test_actual_h100_sm90_and_80gb_are_required(self):
        for name,memory,major,minor in [('NVIDIA A100',80_000_000_000,8,0),
                                      ('NVIDIA H200',140_000_000_000,9,0),
                                      ('NVIDIA H100',80_000_000_000,8,9),
                                      ('NVIDIA H100',48_000_000_000,9,0)]:
            with self.assertRaises(Rejected):h100_gpu_evidence(name,memory,major,minor,'fixture','12.4')
        evidence=h100_gpu_evidence('NVIDIA H100 80GB HBM3',80_000_000_000,9,0,'fixture','12.4')
        self.assertEqual(evidence['computeCapability'],[9,0])
        self.assertEqual(evidence['source'],'CUDA_RUNTIME_QUERY')

    def test_packaged_kernel_failure_stops_before_expensive_engine_initialization(self):
        native=NativeEngine()
        with (patch('engine.h100_preflight',side_effect=Rejected('H100_NATIVE_KERNEL_PREFLIGHT_FAILED')),
              patch.object(native,'initialize') as initialize):
            with self.assertRaisesRegex(Rejected,'H100_NATIVE_KERNEL_PREFLIGHT_FAILED'):
                native(None,None,h100_job(),None,None)
            initialize.assert_not_called()

    def test_safe_probe_error_and_gpu_provenance_without_live_gpu_claim(self):
        job=h100_job()
        fake=SimpleNamespace(__version__='OFFLINE_FIXTURE',version=SimpleNamespace(cuda='12.4'),
            cuda=SimpleNamespace(is_available=lambda:True,get_device_capability=lambda _: (9,0),
                get_device_properties=lambda _:SimpleNamespace(name='NVIDIA H100',total_memory=80_000_000_000)))
        with self.assertRaisesRegex(Rejected,'H100_NATIVE_KERNEL_PREFLIGHT_FAILED'):
            h100_preflight(job,enabled_context(job),fake,lambda _: (_ for _ in ()).throw(RuntimeError('private error')))
        proof=h100_preflight(job,enabled_context(job),fake,lambda _: {'status':'PASS','fixtureOnly':True})
        self.assertTrue(proof['kernelPreflight']['fixtureOnly'])
        self.assertEqual(proof['torch'],'OFFLINE_FIXTURE')
        self.assertIn('REQUIRES_PROVIDER_READBACK',proof['imageIdentitySource'])


class _OfflineTensor(np.ndarray):
    """Small CPU double for adapter wiring, never evidence of CUDA execution."""
    @property
    def is_cuda(self):return True
    @property
    def device(self):return 'OFFLINE_CUDA_INTERFACE_FIXTURE'
    def contiguous(self):return self
    def float(self):return self.astype(np.float32)
    def to(self,*,dtype):return self.astype(dtype)
    def permute(self,*dimensions):return self.transpose(dimensions)
    def unsqueeze(self,dimension):return np.expand_dims(self,dimension)


def _offline_tensor(value,dtype=None):
    return np.asarray(value,dtype=dtype).view(_OfflineTensor)


class _OfflineTorch:
    float32=np.float32
    int32=np.int32
    @staticmethod
    def isfinite(value):return np.isfinite(value)
    @staticmethod
    def ones_like(value):return np.ones_like(value)
    @staticmethod
    def stack(values,dim):return _offline_tensor(np.stack(values,axis=dim))
    @staticmethod
    def zeros(shape,*,device,dtype):return _offline_tensor(np.zeros(shape,dtype=dtype))
    @staticmethod
    def where(condition,first,second):return _offline_tensor(np.where(condition,first,second))


class _OfflineDrtk:
    """A CPU triangle fixture with DRTK tensor shapes, not native parity QA."""
    def __init__(self):self.calls=[]
    @staticmethod
    def barycentric(vertices,faces,height,width):
        points=vertices[0,np.asarray(faces)[0],:2].astype(np.float64)
        yy,xx=np.mgrid[:height,:width]
        pixels=np.stack((xx,yy),axis=-1)
        a,b,c=points
        first=(pixels-c)@np.linalg.inv(np.column_stack((a-c,b-c))).T
        return np.concatenate((first,1-first.sum(axis=-1,keepdims=True)),axis=-1)
    def rasterize(self,vertices,faces,*,height,width):
        self.calls.append({'height':height,'width':width,'vertices':vertices.copy()})
        bary=self.barycentric(vertices,faces,height,width)
        return _offline_tensor(np.where((bary>=0).all(axis=-1),0,-1)[None],np.int32)
    def render(self,vertices,faces,index):
        bary=self.barycentric(vertices,faces,index.shape[1],index.shape[2])
        return None,_offline_tensor(bary.transpose(2,0,1)[None],np.float32)
    def interpolate(self,attributes,faces,index,weights):
        # This fixture contains exactly one face. The adapter must zero its
        # uncovered output, as native DRTK's background cannot be a face ID.
        values=np.asarray(attributes)[0,np.asarray(faces)[0]]
        pixels=np.einsum('bkhw,kc->bchw',weights,values)
        return _offline_tensor(pixels,np.float32)


class H100UvScope(unittest.TestCase):
    def setUp(self):
        self.context=uv_adapter.RasterizeCudaContext()
        self.positions=_offline_tensor([[[-1,1,0,1],[1,1,0,1],[-1,-1,0,1]]],np.float32)
        self.faces=_offline_tensor([[0,1,2]],np.int32)

    def raster(self,resolution):
        return uv_adapter.rasterize(self.context,self.positions,self.faces,resolution)

    def test_full_adapter_routes_8192_only_inside_h100_scope_and_resets(self):
        backend=_OfflineDrtk()
        with patch.object(uv_adapter,'_dependencies',return_value=(_OfflineTorch,backend)) as dependencies:
            with self.assertRaisesRegex(ValueError,'INVALID_UV_RESOLUTION'):self.raster([16,8192])
            dependencies.assert_not_called()
            with uv_adapter.h100_texture_bake():
                raster,derivatives=self.raster([16,8192])
                self.assertIsNone(derivatives)
                self.assertEqual(raster.shape,(1,16,8192,4))
                self.assertEqual((backend.calls[0]['height'],backend.calls[0]['width']),(16,8192))
                np.testing.assert_allclose(backend.calls[0]['vertices'][0],
                                           [[-.5,-.5,1],[8191.5,-.5,1],[-.5,15.5,1]])
                np.testing.assert_allclose(raster[0,0,0],
                                           [1-.5/8192-.5/16,.5/8192,.5/16,1],atol=1e-6)
                self.assertTrue(np.all(raster[0,-1,-1]==0))
                attributes=_offline_tensor([[[1,0],[0,1],[.5,.5]]],np.float32)
                values,_=uv_adapter.interpolate(attributes,raster,self.faces)
                expected=np.array([1-.5/8192-.5/16+.25/16,.5/8192+.25/16])
                np.testing.assert_allclose(values[0,0,0],expected,atol=1e-6)
                self.assertTrue(np.all(values[0,-1,-1]==0))
                with self.assertRaisesRegex(ValueError,'INVALID_UV_RESOLUTION'):self.raster([16,8193])
            dependencies.reset_mock()
            with self.assertRaisesRegex(ValueError,'INVALID_UV_RESOLUTION'):self.raster([16,8192])
            dependencies.assert_not_called()
            self.assertEqual(self.raster([16,4096])[0].shape,(1,16,4096,4))

    def test_exception_nested_scope_and_thread_do_not_leak_8192(self):
        with patch.object(uv_adapter,'_dependencies',return_value=(_OfflineTorch,_OfflineDrtk())):
            with self.assertRaisesRegex(RuntimeError,'OFFLINE_BAKE_FAILURE'):
                with uv_adapter.h100_texture_bake():
                    with uv_adapter.h100_texture_bake():
                        self.assertEqual(self.raster([16,8192])[0].shape[2],8192)
                    self.assertEqual(self.raster([16,8192])[0].shape[2],8192)
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        with self.assertRaisesRegex(ValueError,'INVALID_UV_RESOLUTION'):
                            pool.submit(self.raster,[16,8192]).result()
                    raise RuntimeError('OFFLINE_BAKE_FAILURE')
            with self.assertRaisesRegex(ValueError,'INVALID_UV_RESOLUTION'):self.raster([16,8192])

    def test_pure_uv_default_4096_and_reviewed_override_remain_bounded(self):
        with self.assertRaisesRegex(ValueError,'INVALID_UV_RESOLUTION'):validate_resolution([8192,8192])
        with self.assertRaisesRegex(ValueError,'INVALID_UV_RESOLUTION'):clip_to_pixel(0,0,8192,8192)
        self.assertEqual(validate_resolution([8192,8192],max_resolution=8192),(8192,8192))
        self.assertEqual(clip_to_pixel(0,0,8192,8192,max_resolution=8192),(4095.5,4095.5))
        for limit in (True,8193,16384,float('inf')):
            with self.assertRaisesRegex(ValueError,'INVALID_UV_RESOLUTION_LIMIT'):
                validate_resolution([8192,8192],max_resolution=limit)

    def test_pinned_trimesh_export_explains_one_derivative_v_correction(self):
        """DRTK fixture + real GLB serialization; no native-model likeness claim.

        TRELLIS.2 75fbf018 postprocess.py flips V before TextureVisuals;
        trimesh 4.11.1 flips V again when writing the glTF accessor. The DRTK
        top-left raster convention therefore requires one GAME-only correction.
        """
        import trimesh
        with patch.object(uv_adapter,'_dependencies',return_value=(_OfflineTorch,_OfflineDrtk())):
            raster,_=self.raster([16,16])
            attributes=_offline_tensor([[[1,0,0],[1,0,0],[0,0,1]]],np.float32)
            colors,_=uv_adapter.interpolate(attributes,raster,self.faces)
        atlas=Image.fromarray(np.round(colors[0]*255).astype(np.uint8))
        original_uv=np.array([[0.,1.],[1.,1.],[0.,0.]])
        trellis_uv=original_uv.copy();trellis_uv[:,1]=1-trellis_uv[:,1]
        mesh=trimesh.Trimesh(vertices=[[0,0,0],[1,0,0],[0,1,0]],faces=[[0,1,2]],process=False,
            visual=trimesh.visual.TextureVisuals(uv=trellis_uv,
                material=trimesh.visual.material.PBRMaterial(baseColorTexture=atlas)))
        raw=mesh.export(file_type='glb',extension_webp=False)
        json_size=struct.unpack_from('<I',raw,12)[0]
        doc=json.loads(raw[20:20+json_size]);binary_start=28+json_size
        def view(index):
            item=doc['bufferViews'][index];start=binary_start+item.get('byteOffset',0)
            return raw[start:start+item['byteLength']]
        accessor=doc['accessors'][doc['meshes'][0]['primitives'][0]['attributes']['TEXCOORD_0']]
        exported_uv=np.frombuffer(view(accessor['bufferView']),dtype='<f4',count=6,
                                  offset=accessor.get('byteOffset',0)).reshape(3,2)
        np.testing.assert_allclose(exported_uv,original_uv)
        image=doc['images'][doc['textures'][0]['source']]
        with Image.open(io.BytesIO(view(image['bufferView']))) as embedded:
            pixels=np.asarray(embedded.convert('RGB'))
            np.testing.assert_array_equal(pixels,np.asarray(atlas))
        # A covered point near original V=1 belongs to the red top of the baked
        # atlas. Raw GLB's double-flipped accessor samples the blue bottom.
        weights=np.asarray(raster[0,0,0,:3])
        raw_v=float(weights@exported_uv[:,1]);corrected_v=1-raw_v
        expected_red=pixels[0,0,0]
        self.assertNotEqual(pixels[min(15,int(raw_v*16)),0,0],expected_red)
        self.assertEqual(pixels[min(15,int(corrected_v*16)),0,0],expected_red)


class ExportedTextureEvidence(unittest.TestCase):
    def test_real_8192_embedded_pixels_decode_but_do_not_prove_8192_source_detail(self):
        with tempfile.TemporaryDirectory() as temp:
            path=fixture_glb(Path(temp)/'fixture.glb',fixture_png(8192))
            evidence=inspect_glb_textures(path)
            self.assertEqual((evidence['images'][0]['width'],evidence['images'][0]['height']),(8192,8192))
            self.assertEqual(evidence['images'][0]['roles'],['baseColor','metallicRoughness'])
            self.assertTrue(evidence['images'][0]['decoded'])
            self.assertFalse(evidence['observed8KDetailClaimed'])
            self.assertEqual(len(evidence['glbSha256']),64)

    def test_settings_cannot_hide_lower_resolution_material(self):
        with tempfile.TemporaryDirectory() as temp:
            path=fixture_glb(Path(temp)/'small.glb',fixture_png(16),
                lambda doc:doc.update(extras={'requestedTextureSize':8192,'quality':'8K'}))
            with self.assertRaisesRegex(Rejected,'TEXTURE_DIMENSIONS_OR_FORMAT_MISMATCH'):
                inspect_glb_textures(path)
            self.assertEqual(inspect_glb_textures(path,16)['images'][0]['width'],16)

    def test_inactive_textured_mesh_cannot_qualify_the_visible_untextured_model(self):
        def hide_textured_mesh(doc):
            primitive=copy.deepcopy(doc['meshes'][0]['primitives'][0]);primitive.pop('material')
            doc['meshes'].append({'primitives':[primitive]})
            doc['nodes'][0]['mesh']=1
        with tempfile.TemporaryDirectory() as temp:
            path=fixture_glb(Path(temp)/'inactive.glb',fixture_png(16),hide_textured_mesh)
            with self.assertRaisesRegex(Rejected,'BASE_COLOR_TEXTURE_REQUIRED'):
                inspect_glb_textures(path,16)

    def test_external_uri_ranges_and_noninteger_indices_are_rejected_without_fetching(self):
        mutations=(lambda doc:doc['images'][0].update(uri='https://example.invalid/secret.png'),
                   lambda doc:doc['bufferViews'][3].update(byteOffset=-1),
                   lambda doc:doc['bufferViews'][3].update(byteLength=2**32),
                   lambda doc:doc['textures'][0].update(source=True),
                   lambda doc:doc['images'][0].update(mimeType='image/ktx2'),
                   lambda doc:doc['materials'][0]['pbrMetallicRoughness'].pop('baseColorTexture'))
        with tempfile.TemporaryDirectory() as temp:
            for mutation in mutations:
                path=fixture_glb(Path(temp)/'invalid.glb',fixture_png(16),mutation)
                with self.assertRaises(Rejected):inspect_glb_textures(path,16)

    def test_truncated_pixel_data_is_not_accepted_from_png_header(self):
        with tempfile.TemporaryDirectory() as temp:
            png=fixture_png(16)
            # Retain the valid PNG size/header, remove its compressed pixels.
            path=fixture_glb(Path(temp)/'truncated.glb',png[:45])
            with self.assertRaisesRegex(Rejected,'EMBEDDED_TEXTURE_DECODE_FAILED'):
                inspect_glb_textures(path,16)


if __name__=='__main__':unittest.main(verbosity=2)
