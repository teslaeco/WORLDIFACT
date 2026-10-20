"""Native whole-object TRELLIS.2 + independent Blender process.
Runtime/model bundle is installed and license-reviewed BEFORE paid deployment.
No download-on-request, no public demo, no external geometry API, no CPU fallback.
"""
from __future__ import annotations
import hashlib,io,json,math,os,re,signal,struct,subprocess,sys,time
from contextlib import nullcontext
from pathlib import Path
from contracts import Rejected,QUALITY_REVISION,H100_PRINT_REVISION,GENERIC_REVISION,integer,validate_print_profile
from storage import digest,MAX_ARTIFACT
from trellis_mit_patch import audit as verify_commercial_upstream_patch
MODEL='microsoft/TRELLIS.2-4B'
CODE_REVISION='75fbf0183001ed9876c8dbb35de6b68552ee08bd'
WEIGHTS_REVISION='af44b45f2e35a493886929c6d786e563ec68364d'
PARTS=('sparse_structure_decoder','sparse_structure_flow_model','shape_slat_decoder',
 'shape_slat_flow_model_512','shape_slat_flow_model_1024','tex_slat_decoder','tex_slat_flow_model_512','tex_slat_flow_model_1024')

# Exact reviewed constants only. Neither an exception message prefix nor an
# arbitrary exception class name is safe diagnostic output for private jobs.
H100_FAILURE_CODES=frozenset('''
ARTIFACT_READBACK_MISMATCH BASE_COLOR_TEXTURE_REQUIRED BLENDER_MESH_REQUIRED
BLENDER_RUNTIME_MISSING BLENDER_RUNTIME_REQUIRED BUNDLE_FILE_HASH_MISMATCH
BUNDLE_HASHES_REQUIRED BUNDLE_PATH_ESCAPE BUNDLE_REVISION_OR_LICENSE_REVIEW_REQUIRED
CHECKPOINT_COMMIT_CONFLICT COMMERCIAL_RASTERIZER_BUNDLE_NOT_VERIFIED CONNECTIVITY_ITERATION_LIMIT
CUDA_24GB_REQUIRED DEGENERATE_HOLE_LOOP DEGENERATE_PRINT_TRIANGLE
DRTK_UNEXPECTED_INTERPOLATION_SHAPE DRTK_UNEXPECTED_RASTER_SHAPE DUPLICATE_EXPORT_CHECKPOINT
EMBEDDED_IMAGE_RANGE_INVALID EMBEDDED_TEXTURE_DECODE_FAILED EMPTY_GEOMETRY EMPTY_MESH
EMPTY_OR_NONFINITE_EXTENT EXISTING_INCOMPLETE_JOB_RECONCILIATION_REQUIRED EXPLICIT_MASK_REQUIRED
EXPORT_CHECKPOINTS_MISSING EXPORT_CHECKPOINT_ACK_TIMEOUT EXPORT_CHECKPOINT_MISMATCH
EXPORT_CHECKPOINT_NOT_ACKNOWLEDGED EXPORT_OR_RENDER_MISSING EXTERNAL_GLTF_RESOURCE
FACE_INDEX_OUT_OF_RANGE FALSE_APPROVAL FALSE_SUPPLIER_APPROVAL GEOMETRY_RESOURCE_LIMIT
GLB_SIZE_LIMIT GPU_WORKER_DISABLED H100_CUDA_80GB_REQUIRED H100_CUDA_UNAVAILABLE
H100_CUMESH_KERNEL_MISMATCH H100_DRTK_COVERAGE_MISMATCH H100_DRTK_INTERPOLATION_MISMATCH
H100_EXPERIMENT_IDENTITY_MISMATCH H100_FLASH_ATTENTION_MISMATCH H100_IMMUTABLE_IMAGE_REQUIRED
H100_NATIVE_KERNEL_PREFLIGHT_FAILED H100_PRINT_EXPERIMENT_DISABLED H100_PRINT_EXPERIMENT_NOT_BOUND
H100_RUNTIME_EVIDENCE_MISSING H100_SM90_REQUIRED H100_TEXTURE_EVIDENCE_MISSING
HOLE_BOUNDARY_WINDING_INCONSISTENT HOLE_COUNT_LIMIT HOLE_DIAMETER_LIMIT HOLE_LOOP_EDGE_LIMIT
HOLE_REQUIRES_EXPLICIT_DIAMETER INCOMPLETE_MAKE_EXPORT_SET INVALID_ANALYSIS_LIMITS
INVALID_ARTIFACT INVALID_BUCKET INVALID_BUNDLE_PATH INVALID_CHECKPOINT_PATH
INVALID_CLIP_SPACE_COORDINATES INVALID_COVERED_PIXEL INVALID_DECODER_OUTPUT
INVALID_DECODER_RESOLUTION INVALID_EXPECTED_COMPONENTS INVALID_EXPORT_CHECKPOINT
INVALID_EXPORT_CHECKPOINT_PATH INVALID_FACE_INDEX INVALID_FACE_INDICES INVALID_FOREGROUND_MASK
INVALID_GLB INVALID_GLB_JSON INVALID_GPU_UV_GEOMETRY INVALID_GPU_UV_INTERPOLATION
INVALID_H100_PRINT_PROFILE INVALID_HOLE_EDGE_LIMIT INVALID_HOLE_LOOP INVALID_INPUT_RESOLUTION
INVALID_NORMAL_REPAIR_FLAG INVALID_OWNER_EXPORT_PROFILE INVALID_PRINT_EXPORT_GEOMETRY
INVALID_PRINT_EXPORT_INPUT INVALID_PRINT_PROFILE INVALID_PRINT_PROFILE_LAYER_HEIGHT
INVALID_PRINT_QA INVALID_PRINT_REPORT INVALID_REFERENCE_IMAGE INVALID_RUNPOD_ENVELOPE
INVALID_SCALE_FACTOR INVALID_SOURCE_GLB INVALID_STORAGE_ENDPOINT INVALID_STRUCTURAL_REPAIR_OPT_IN
INVALID_TEXTURE_ACTIVE_SCENE INVALID_TEXTURE_GLB INVALID_TEXTURE_GLB_BIN INVALID_TEXTURE_GLTF
INVALID_TEXTURE_GLTF_MESH INVALID_TEXTURE_GLTF_RESOURCES INVALID_TEXTURE_INDEX
INVALID_TEXTURE_MATERIAL INVALID_TEXTURE_SCENE_NODE INVALID_UV_FACE_INDEX INVALID_UV_RASTER_FACE_ID
INVALID_UV_RESOLUTION INVALID_UV_RESOLUTION_LIMIT INVALID_VERTICES INVALID_VOXEL_BOUNDS
INVALID_VOXEL_REQUEST JOB_EXECUTION_DEADLINE JOB_ID_REUSED_WITH_DIFFERENT_INPUT
MAKE_EXPORT_GROUP_INCOMPLETE MAKE_TOPOLOGY_NOT_ACCEPTED MASK_DIMENSIONS_DIFFER MASK_EMPTY
MASK_SIZE_MISMATCH MISSING_CHECKPOINT_PART NATIVE_SOURCE_CHANGED NONCONVEX_HOLE_LOOP
NONFINITE_GEOMETRY NONFINITE_VERTICES NONPLANAR_HOLE_LOOP NO_GLTF_MESH NO_MESH NO_REPAIR_REQUESTED
PHYSICAL_EXTENT_OUT_OF_RANGE PRINT_PROFILE_UNITS_MUST_BE_MM QA_REPORT_TOO_LARGE
QUALITY_CUDA_80GB_REQUIRED RAW_OUTPUT_MISSING RECEIPT_TOO_LARGE REFERENCE_HASH_MISMATCH
REPAIR_CHANGED_COMPONENT_COUNT REPAIR_REQUIRES_EXPLICIT_EVALUATED_SOURCE
REPAIR_REQUIRES_PHYSICAL_SCALE REPAIR_REQUIRES_STATIC_DERIVATIVE RESULT_COMMIT_CONFLICT
RESULT_FINGERPRINT_MISMATCH SELECTED_LOOP_IS_NOT_A_BOUNDARY SELF_CROSSING_HOLE_LOOP
SEPARATE_VOXEL_REPAIR_STEP SEPARATE_WELD_AND_TARGETED_HOLE_STEPS SOURCE_GEOMETRY_CHANGED
STL_COORDINATE_RANGE STORAGE_CLAIM_UNKNOWN STORAGE_OBJECT_TOO_LARGE STORAGE_READ_FAILED
TARGETED_HOLE_FILL_FAILED TEXTURE_DIMENSIONS_OR_FORMAT_MISMATCH TEXTURE_MUST_BE_EMBEDDED
TRIANGLE_INDICES_REQUIRED UNAPPROVED_GEOMETRY_ENGINE UNEXPECTED_PRINT_PROFILE UNHASHED_CHECKPOINT
UNHASHED_IMAGE_ENCODER UNHASHED_PIPELINE UNREPORTED_MAKE_EXPORT UNREVIEWED_UV_CONTEXT
UNSUPPORTED_EMBEDDED_IMAGE UNSUPPORTED_TEXTURE_SOURCE UPSTREAM_REVISION_CHANGED
UV_FACE_INDEX_OUT_OF_BOUNDS VOXEL_COMPONENT_BOUNDS_CHANGE_LIMIT VOXEL_COMPONENT_FUSION_NOT_AUTHORIZED
VOXEL_COMPONENT_MAPPING_INCOMPLETE VOXEL_COMPONENT_MAPPING_NOT_RECIPROCAL
VOXEL_COMPONENT_TRACKING_LIMIT VOXEL_CPU_MEMORY_NOT_VERIFIED VOXEL_FUSION_COMPONENT_TOO_SMALL_TO_TRACK
VOXEL_INSUFFICIENT_CPU_MEMORY VOXEL_OPEN_SURFACE_REQUIRES_ORIENTED_CLEAN_FACES
VOXEL_OUTPUT_COMPONENT_UNACCOUNTED VOXEL_REQUIRES_EXPLICIT_FDM_PROFILE VOXEL_REQUIRES_PHYSICAL_SCALE
VOXEL_RESOURCE_LIMIT VOXEL_SAMPLED_SHAPE_CHANGE_LIMIT VOXEL_SIZE_EXCEEDS_DETAIL_ALLOWANCE
VOXEL_SOURCE_COMPONENT_SPLIT_OR_AMBIGUOUS VOXEL_SOURCE_IS_NOT_AN_OPEN_SURFACE
VOXEL_SOURCE_VOLUME_NOT_VERIFIABLE VOXEL_SURFACE_ESTIMATE_FAILED VOXEL_TOPOLOGY_NOT_ACCEPTED
VOXEL_VOLUME_CHANGE_LIMIT WELD_GRID_PRECISION_LIMIT WELD_REQUIRES_PHYSICAL_SCALE
H100_BLENDER_TIMEOUT H100_BLENDER_NONZERO_EXIT H100_BLENDER_FAILURE_MARKER_INVALID
H100_CUDA_OUT_OF_MEMORY H100_HOST_MEMORY_EXHAUSTED H100_SUBPROCESS_TIMEOUT H100_JOB_TIMEOUT
H100_REJECTED_UNCLASSIFIED H100_VALUE_ERROR H100_RUNTIME_ERROR H100_DEPENDENCY_IMPORT_ERROR
H100_OS_ERROR H100_UNCLASSIFIED_FAILURE
'''.split())
H100_FAILURE_TYPES=frozenset(('Rejected','ValueError','RuntimeError','MemoryError','torch.OutOfMemoryError',
    'TimeoutExpired','TimeoutError','CalledProcessError','ImportError','OSError','Exception'))

def _checked_h100_failure_fields(value):
    if (type(value) is not dict or set(value) not in ({'failureCode','failureType'},
            {'failureCode','failureType','blenderExitCode'})
            or type(value.get('failureCode')) is not str or value['failureCode'] not in H100_FAILURE_CODES
            or type(value.get('failureType')) is not str or value['failureType'] not in H100_FAILURE_TYPES):
        return False
    return ('blenderExitCode' not in value
        or (type(value['blenderExitCode']) is int and -128<=value['blenderExitCode']<=255))

def h100_failure_fields(error,stage):
    """Bounded diagnostics without error text, traceback, filenames or URLs."""
    attached=getattr(error,'h100_diagnostics',None)
    if _checked_h100_failure_fields(attached):return dict(attached)
    actual_type=type(error)
    if (actual_type.__module__,actual_type.__name__) in (
            ('torch','OutOfMemoryError'),('torch.cuda','OutOfMemoryError')):
        code,kind='H100_CUDA_OUT_OF_MEMORY','torch.OutOfMemoryError'
    elif isinstance(error,MemoryError):code,kind='H100_HOST_MEMORY_EXHAUSTED','MemoryError'
    elif isinstance(error,subprocess.TimeoutExpired):
        code,kind=('H100_BLENDER_TIMEOUT' if stage=='BLENDER' else 'H100_SUBPROCESS_TIMEOUT'),'TimeoutExpired'
    elif isinstance(error,subprocess.CalledProcessError):
        code,kind=('H100_BLENDER_NONZERO_EXIT' if stage=='BLENDER' else 'H100_RUNTIME_ERROR'),'CalledProcessError'
    elif isinstance(error,TimeoutError):code,kind='H100_JOB_TIMEOUT','TimeoutError'
    elif isinstance(error,Rejected):code,kind='H100_REJECTED_UNCLASSIFIED','Rejected'
    elif isinstance(error,ValueError):code,kind='H100_VALUE_ERROR','ValueError'
    elif isinstance(error,ImportError):code,kind='H100_DEPENDENCY_IMPORT_ERROR','ImportError'
    elif isinstance(error,RuntimeError):code,kind='H100_RUNTIME_ERROR','RuntimeError'
    elif isinstance(error,OSError):code,kind='H100_OS_ERROR','OSError'
    else:code,kind='H100_UNCLASSIFIED_FAILURE','Exception'
    # A bounded exact constant is useful for our contracts and geometry guards.
    # Unknown values, including plausible-looking constant prefixes, are hidden.
    if (isinstance(error,(ValueError,TimeoutError)) and len(error.args)==1
            and type(error.args[0]) is str and error.args[0] in H100_FAILURE_CODES):
        code=error.args[0]
    fields={'failureCode':code,'failureType':kind}
    result=(error.returncode if isinstance(error,subprocess.CalledProcessError)
            else getattr(error,'blender_exit_code',None))
    if stage=='BLENDER' and type(result) is int and -128<=result<=255:fields['blenderExitCode']=result
    return fields

def _h100_blender_failure(out,result):
    error=Rejected('H100_BLENDER_NONZERO_EXIT')
    error.blender_exit_code=result
    marker=out/'.h100-failure.json'
    if marker.exists() or marker.is_symlink():
        try:
            if marker.is_symlink() or not marker.is_file() or not 1<=marker.stat().st_size<=2048:
                raise ValueError()
            fields=json.loads(marker.read_bytes())
            if not _checked_h100_failure_fields(fields):raise ValueError()
        except Exception:
            fields={'failureCode':'H100_BLENDER_FAILURE_MARKER_INVALID','failureType':'ValueError'}
        if type(result) is int and -128<=result<=255:fields['blenderExitCode']=result
        error.h100_diagnostics=fields
    return error

class ExplicitMaskOnly:
    def __call__(self,*_,**__):raise Rejected('EXPLICIT_MASK_REQUIRED')
    def to(self,*_,**__):return self
    def cpu(self):return self

def inside(root,relative):
    if not isinstance(relative,str) or Path(relative).is_absolute():raise Rejected('INVALID_BUNDLE_PATH')
    path=(root/relative).resolve()
    if not path.is_relative_to(root.resolve()):raise Rejected('BUNDLE_PATH_ESCAPE')
    return path

def load_bundle(root):
    lock=json.loads((root/'worldifact-bundle.json').read_text())
    if lock.get('sourceRevision')!=CODE_REVISION or lock.get('modelRevision')!=WEIGHTS_REVISION or lock.get('dependencyLicensesReviewed') is not True:
        raise Rejected('BUNDLE_REVISION_OR_LICENSE_REVIEW_REQUIRED')
    files=lock.get('files')
    if not isinstance(files,dict) or not files:raise Rejected('BUNDLE_HASHES_REQUIRED')
    for relative,sha in files.items():
        path=inside(root,relative)
        if not isinstance(sha,str) or not re.fullmatch('[a-f0-9]{64}',sha) or not path.is_file() or digest(path)!=sha:
            raise Rejected('BUNDLE_FILE_HASH_MISMATCH')
    cfg=lock.get('pipelineConfig','pipeline.json')
    if cfg not in files:raise Rejected('UNHASHED_PIPELINE')
    config=json.loads(inside(root,cfg).read_text())
    prefixes=lock.get('modelPrefixes',{})
    if set(prefixes)!=set(PARTS):raise Rejected('MISSING_CHECKPOINT_PART')
    for key,value in prefixes.items():
        if value+'.json' not in files or value+'.safetensors' not in files:raise Rejected('UNHASHED_CHECKPOINT')
        config['args']['models'][key]=str(inside(root,value))
    directory=inside(root,lock.get('dinov3Directory'))
    members={str(p.relative_to(root)) for p in directory.rglob('*') if p.is_file()}
    if not members or not members.issubset(files):raise Rejected('UNHASHED_IMAGE_ENCODER')
    config['args']['image_cond_model']={'name':'DinoV3FeatureExtractor','args':{'model_name':str(directory)}}
    config['args']['rembg_model']={'name':'ExplicitMaskOnly','args':{}}
    return config

def prepare(reference,mask,max_resolution=1024):
    from PIL import Image
    if type(max_resolution) is not int or max_resolution not in (512,1024,1536):
        raise Rejected('INVALID_INPUT_RESOLUTION')
    with Image.open(reference) as im:rgba=im.convert('RGBA')
    with Image.open(mask) as im:alpha=im.convert('L')
    if rgba.size!=alpha.size:raise Rejected('MASK_SIZE_MISMATCH')
    box=alpha.point(lambda x:255 if x>204 else 0).getbbox()
    if box is None:raise Rejected('MASK_EMPTY')
    rgba.putalpha(alpha);left,top,right,bottom=box
    size=max(right-left,bottom-top);cx=(left+right)//2;cy=(top+bottom)//2
    rgba=rgba.crop((cx-size//2,cy-size//2,cx+(size+1)//2,cy+(size+1)//2))
    if size>max_resolution:rgba=rgba.resize((max_resolution,max_resolution),Image.Resampling.LANCZOS)
    image=Image.new('RGB',rgba.size,(0,0,0));image.paste(rgba,mask=rgba.getchannel('A'))
    return image

def inference_options(job):
    """Fixed reviewed profiles. No caller-supplied executable/sampler settings."""
    settings=job['settings']
    options={'pipeline_type':{512:'512',1024:'1024_cascade',1536:'1536_cascade'}[settings['resolution']]}
    revision=job.get('revision')
    if revision in (QUALITY_REVISION,H100_PRINT_REVISION,GENERIC_REVISION):
        expected=(1536,8192,1000000) if revision in (H100_PRINT_REVISION,GENERIC_REVISION) else (1536,4096,1000000)
        if (settings['resolution'],settings['textureSize'],settings['targetFaces'])!=expected:
            raise Rejected('INVALID_H100_PRINT_PROFILE' if revision==H100_PRINT_REVISION else 'INVALID_QUALITY_PROFILE')
        # Guidance/rescale remain the pinned model defaults. More sampling steps
        # and a higher token budget are an experiment, not a likeness guarantee.
        options.update(sparse_structure_sampler_params={'steps':24},
                       shape_slat_sampler_params={'steps':24},
                       tex_slat_sampler_params={'steps':24},max_num_tokens=65536)
    return options

def resolution_evidence(requested,voxel_size):
    size=float(voxel_size)
    if not math.isfinite(size) or size<=0:raise Rejected('INVALID_DECODER_RESOLUTION')
    effective=round(1/size)
    if effective<=0 or effective>requested or not math.isclose(1/size,effective,rel_tol=1e-5):
        raise Rejected('INVALID_DECODER_RESOLUTION')
    return {'requestedResolution':requested,'effectiveResolution':effective,
            'resolutionReduced':effective!=requested}

def require_quality_memory(total_bytes):
    # A100 80GB cards report slightly different usable totals. Reject the 48GB
    # and smaller tiers before inference; this is not an OOM-free guarantee.
    if total_bytes<75_000_000_000:raise Rejected('QUALITY_CUDA_80GB_REQUIRED')

def require_h100_context(job,environment=None):
    """An image build does not enable this paid experiment or legacy traffic."""
    environment=os.environ if environment is None else environment
    generic=job.get('revision')==GENERIC_REVISION
    enabled='ENABLE_GENERAL3D_EXPERIMENT' if generic else 'ENABLE_H100_PRINT_EXPERIMENT'
    job_key='WORLDIFACT_GENERAL3D_JOB_ID' if generic else 'WORLDIFACT_H100_PRINT_JOB_ID'
    scope_key='WORLDIFACT_GENERAL3D_SCOPE' if generic else 'WORLDIFACT_H100_PRINT_SCOPE'
    image_key='WORLDIFACT_GENERAL3D_IMAGE' if generic else 'WORLDIFACT_H100_PRINT_IMAGE'
    if environment.get(enabled)!='true':
        raise Rejected('GENERAL3D_EXPERIMENT_DISABLED' if generic else 'H100_PRINT_EXPERIMENT_DISABLED')
    if environment.get(job_key)!=job['jobId'] or environment.get(scope_key)!=job['scope']:
        raise Rejected('GENERIC3D_IDENTITY_MISMATCH' if generic else 'H100_EXPERIMENT_IDENTITY_MISMATCH')
    image=environment.get(image_key,'')
    if not re.fullmatch(r'ghcr.io/teslaeco/worldifact-runpod3d@sha256:[a-f0-9]{64}',image):
        raise Rejected('H100_IMMUTABLE_IMAGE_REQUIRED')
    return image

def h100_gpu_evidence(name,total_bytes,major,minor,torch_version,cuda_build):
    if (not isinstance(name,str) or re.search(r'\bH100\b',name) is None
            or type(major) is not int or type(minor) is not int or (major,minor)!=(9,0)):
        raise Rejected('H100_SM90_REQUIRED')
    if type(total_bytes) is not int or total_bytes<75_000_000_000:
        raise Rejected('H100_CUDA_80GB_REQUIRED')
    return {'name':name,'vramBytes':total_bytes,'computeCapability':[major,minor],
            'torch':str(torch_version),'cudaBuild':str(cuda_build),'source':'CUDA_RUNTIME_QUERY'}

def h100_native_kernel_probe(torch):
    """Execute the actual packaged kernels before loading reconstruction weights.

    Pinned APIs: CuMesh 12289e1062, DRTK 43c3095d01 and flash-attn 2.7.3.
    This tests startup compatibility; it does not certify full inference or 8K.
    """
    import numpy as np
    from cumesh import CuMesh
    from flash_attn import flash_attn_func
    from worldifact_drtk_uv import RasterizeCudaContext,rasterize,interpolate

    vertices=torch.tensor([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]],device='cuda',dtype=torch.float32)
    faces=torch.tensor([[0,1,2]],device='cuda',dtype=torch.int32)
    mesh=CuMesh();mesh.init(vertices,faces);mesh.compute_face_normals()
    normals=mesh.read_face_normals().cpu().numpy()
    if normals.shape!=(1,3) or not np.allclose(normals,[[0,0,1]],atol=1e-5):
        raise Rejected('H100_CUMESH_KERNEL_MISMATCH')

    h,w=64,96
    ndc=np.array([[-.88,.8],[-.12,.7],[-.65,-.8],[.1,.8],[.85,-.8],[.85,.7]],dtype=np.float32)
    homogeneous=np.array([.5,1.2,2.,.8,1.7,1.],dtype=np.float32)
    positions=np.column_stack((ndc*homogeneous[:,None],np.zeros(6),homogeneous))
    indices=np.array([[0,1,2],[3,4,5]],dtype=np.int32)
    attributes=np.arange(30,dtype=np.float32).reshape(6,5)/30
    triangles=torch.tensor(indices,device='cuda')
    raster,_=rasterize(RasterizeCudaContext(),
        torch.tensor(positions[None],device='cuda',dtype=torch.float32),triangles,[h,w])
    interpolated,_=interpolate(torch.tensor(attributes[None],device='cuda'),raster,triangles)
    got,values=raster.cpu().numpy()[0],interpolated.cpu().numpy()[0]
    y,x=np.mgrid[:h,:w];pixels=np.stack((2*(x+.5)/w-1,1-2*(y+.5)/h),axis=-1)
    exterior=np.ones((h,w),dtype=bool);errors=[];counts=[]
    for index,face in enumerate(indices):
        a,b,c=ndc[face].astype(np.float64)
        first=(pixels-c)@np.linalg.inv(np.column_stack((a-c,b-c))).T
        bary=np.concatenate((first,1-first.sum(axis=-1,keepdims=True)),axis=-1)
        inside=bary.min(axis=-1)>.03;exterior &= bary.min(axis=-1)<-.03
        if inside.sum()<=100 or not np.all(got[inside,3]==index+1):
            raise Rejected('H100_DRTK_COVERAGE_MISMATCH')
        errors.extend((float(np.abs(got[inside,:3]-bary[inside]).max()),
                       float(np.abs(values[inside]-bary[inside]@attributes[face]).max())))
        counts.append(int(inside.sum()))
    if (exterior.sum()<=100 or not np.all(got[exterior]==0)
            or not np.all(values[exterior]==0) or not max(errors)<5e-5):
        raise Rejected('H100_DRTK_INTERPOLATION_MISMATCH')

    # Zero q/k gives uniform attention, so the CPU mean is an independent oracle.
    q=torch.zeros((1,8,1,32),device='cuda',dtype=torch.float16)
    v=torch.arange(256,device='cuda',dtype=torch.float16).reshape(1,8,1,32)/256
    attended=flash_attn_func(q,q,v,dropout_p=0.,causal=False).float().cpu().numpy()
    expected=np.arange(256,dtype=np.float32).reshape(1,8,1,32).mean(axis=1,keepdims=True)/256
    attention_error=float(np.abs(attended-expected).max())
    if not math.isfinite(attention_error) or attention_error>1e-3:
        raise Rejected('H100_FLASH_ATTENTION_MISMATCH')
    torch.cuda.synchronize()
    return {'status':'PASS','cuMeshFaceNormals':'PASS',
            'drtk':{'interiorPixels':counts,'backgroundPixels':int(exterior.sum()),
                    'maximumAbsoluteError':max(errors)},
            'flashAttentionMaximumAbsoluteError':attention_error,
            'fullInferenceTested':False,'texture8192Tested':False}

def h100_preflight(job,environment=None,torch_module=None,kernel_probe=None):
    image=require_h100_context(job,environment)
    if torch_module is None:
        import torch as torch_module
    if not torch_module.cuda.is_available():raise Rejected('H100_CUDA_UNAVAILABLE')
    gpu=torch_module.cuda.get_device_properties(0)
    major,minor=torch_module.cuda.get_device_capability(0)
    proof=h100_gpu_evidence(gpu.name,gpu.total_memory,major,minor,
                           torch_module.__version__,torch_module.version.cuda)
    try:probe=(kernel_probe or h100_native_kernel_probe)(torch_module)
    except Rejected:raise
    except Exception:raise Rejected('H100_NATIVE_KERNEL_PREFLIGHT_FAILED') from None
    if type(probe) is not dict or probe.get('status')!='PASS':
        raise Rejected('H100_NATIVE_KERNEL_PREFLIGHT_FAILED')
    proof.update(kernelPreflight=probe,configuredImage=image,
                 imageIdentitySource='OPERATOR_CONFIGURATION_REQUIRES_PROVIDER_READBACK')
    return proof

def inspect_glb_textures(path,expected_size=8192):
    """Decode embedded material images from the delivered GLB, not its settings.

    No URL/data-URI loading, resizing or substitute 8K image is allowed here.
    Dimensions prove an exported atlas size, not 8K observed reference detail.
    """
    from PIL import Image
    path=Path(path)
    if (not integer(expected_size,1,8192) or path.is_symlink() or not path.is_file()
            or not 28<=path.stat().st_size<=MAX_ARTIFACT):
        raise Rejected('INVALID_TEXTURE_GLB')
    with path.open('rb') as source:
        try:
            header=source.read(20)
            magic,version,total,n,kind=struct.unpack('<IIIII',header)
            if (magic!=0x46546c67 or version!=2 or total!=path.stat().st_size
                    or kind!=0x4e4f534a or n%4 or not 1<=n<=4*1024*1024 or n+28>total):
                raise Rejected('INVALID_TEXTURE_GLB')
            doc=json.loads(source.read(n))
            binary_length,binary_kind=struct.unpack('<II',source.read(8))
            binary_start=source.tell()
            if binary_kind!=0x004e4942 or binary_length%4 or binary_start+binary_length!=total:
                raise Rejected('INVALID_TEXTURE_GLB_BIN')
        except Rejected:raise
        except Exception:raise Rejected('INVALID_TEXTURE_GLB') from None
        if (type(doc) is not dict or type(doc.get('asset')) is not dict
                or doc['asset'].get('version')!='2.0'):
            raise Rejected('INVALID_TEXTURE_GLTF')
        buffers=doc.get('buffers');views=doc.get('bufferViews');images=doc.get('images')
        textures=doc.get('textures');materials=doc.get('materials');meshes=doc.get('meshes')
        if (type(buffers) is not list or len(buffers)!=1 or type(buffers[0]) is not dict
                or 'uri' in buffers[0] or not integer(buffers[0].get('byteLength'),1,binary_length)
                or binary_length-buffers[0]['byteLength']>3
                or type(views) is not list or not 1<=len(views)<=16384
                or type(images) is not list or not 1<=len(images)<=16
                or type(textures) is not list or not 1<=len(textures)<=64
                or type(materials) is not list or not 1<=len(materials)<=4096
                or type(meshes) is not list or not 1<=len(meshes)<=4096):
            raise Rejected('INVALID_TEXTURE_GLTF_RESOURCES')
        if any(type(im) is not dict or 'uri' in im for im in images):
            raise Rejected('TEXTURE_MUST_BE_EMBEDDED')
        # An unused 8K image or an invisible mesh cannot qualify the shown model.
        scenes=doc.get('scenes');nodes=doc.get('nodes');scene_index=doc.get('scene',0)
        if (type(scenes) is not list or not 1<=len(scenes)<=256
                or not integer(scene_index,0,len(scenes)-1)
                or type(scenes[scene_index]) is not dict
                or type(scenes[scene_index].get('nodes')) is not list
                or type(nodes) is not list or not 1<=len(nodes)<=16384):
            raise Rejected('INVALID_TEXTURE_ACTIVE_SCENE')
        pending=list(scenes[scene_index]['nodes']);seen=set();active_meshes=set()
        while pending:
            index=pending.pop()
            if not integer(index,0,len(nodes)-1):raise Rejected('INVALID_TEXTURE_SCENE_NODE')
            if index in seen:continue
            seen.add(index);node=nodes[index]
            if type(node) is not dict or type(node.get('children',[])) is not list:
                raise Rejected('INVALID_TEXTURE_SCENE_NODE')
            children=node.get('children',[])
            if len(children)>len(nodes):raise Rejected('INVALID_TEXTURE_SCENE_NODE')
            pending.extend(children)
            if 'mesh' in node:
                if not integer(node['mesh'],0,len(meshes)-1):raise Rejected('INVALID_TEXTURE_GLTF_MESH')
                active_meshes.add(node['mesh'])
        if not active_meshes:raise Rejected('INVALID_TEXTURE_ACTIVE_SCENE')
        used_materials=set();no_material_primitives=0
        for mesh_index in sorted(active_meshes):
            mesh=meshes[mesh_index]
            primitives=mesh.get('primitives') if type(mesh) is dict else None
            if type(primitives) is not list or not primitives:raise Rejected('INVALID_TEXTURE_GLTF_MESH')
            for primitive in primitives:
                material=primitive.get('material') if type(primitive) is dict else None
                if material is not None:
                    if not integer(material,0,len(materials)-1):raise Rejected('INVALID_TEXTURE_MATERIAL')
                    used_materials.add(material)
                else:no_material_primitives+=1
        image_roles={};untextured=0
        for material_index in sorted(used_materials):
            material=materials[material_index]
            if type(material) is not dict:raise Rejected('INVALID_TEXTURE_MATERIAL')
            pbr=material.get('pbrMetallicRoughness',{})
            if type(pbr) is not dict:raise Rejected('INVALID_TEXTURE_MATERIAL')
            roles={role:pbr.get(role+'Texture') for role in ('baseColor','metallicRoughness')}
            roles.update({role:material.get(role+'Texture') for role in ('normal','occlusion','emissive')})
            if not any(info is not None for info in roles.values()):untextured+=1
            for role,info in roles.items():
                if info is None:continue
                if type(info) is not dict or not integer(info.get('index'),0,len(textures)-1):
                    raise Rejected('INVALID_TEXTURE_INDEX')
                texture=textures[info['index']]
                if (type(texture) is not dict or texture.get('extensions')
                        or not integer(texture.get('source'),0,len(images)-1)):
                    raise Rejected('UNSUPPORTED_TEXTURE_SOURCE')
                image_roles.setdefault(texture['source'],set()).add(role)
        if not image_roles or not any('baseColor' in roles for roles in image_roles.values()):
            raise Rejected('BASE_COLOR_TEXTURE_REQUIRED')
        decoded=[]
        for index,roles in sorted(image_roles.items()):
            image=images[index]
            if (image.get('mimeType') not in ('image/png','image/jpeg')
                    or not integer(image.get('bufferView'),0,len(views)-1)):
                raise Rejected('UNSUPPORTED_EMBEDDED_IMAGE')
            view=views[image['bufferView']]
            if (type(view) is not dict or type(view.get('buffer')) is not int or view['buffer']!=0
                    or not integer(view.get('byteOffset',0),0,buffers[0]['byteLength'])
                    or not integer(view.get('byteLength'),1,MAX_ARTIFACT)
                    or view.get('byteOffset',0)+view['byteLength']>buffers[0]['byteLength']):
                raise Rejected('EMBEDDED_IMAGE_RANGE_INVALID')
            source.seek(binary_start+view.get('byteOffset',0));raw=source.read(view['byteLength'])
            try:
                with Image.open(io.BytesIO(raw)) as im:
                    if (im.format!=('PNG' if image['mimeType']=='image/png' else 'JPEG')
                            or getattr(im,'n_frames',1)!=1 or im.size!=(expected_size,expected_size)):
                        raise Rejected('TEXTURE_DIMENSIONS_OR_FORMAT_MISMATCH')
                    im.load()  # Header metadata alone does not verify an image.
                    decoded.append({'imageIndex':index,'roles':sorted(roles),'width':im.width,
                                    'height':im.height,'mode':im.mode,'mime':image['mimeType'],
                                    'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
                                    'decoded':True})
            except Rejected:raise
            except Exception:raise Rejected('EMBEDDED_TEXTURE_DECODE_FAILED') from None
        return {'status':'VERIFIED_EXPORTED_TEXTURE_DIMENSIONS','expectedWidth':expected_size,
                'expectedHeight':expected_size,'images':decoded,'untexturedMaterials':untextured,
                'activeMeshCount':len(active_meshes),'primitivesWithoutMaterial':no_material_primitives,
                'unreferencedImageCount':len(images)-len(image_roles),
                'glbSha256':digest(path),'observed8KDetailClaimed':False,
                'detailOrigin':'REQUIRES_ENGINE_PROVENANCE; DIMENSIONS_ALONE_DO_NOT_PROVE_NATIVE_DETAIL'}

class NativeEngine:
    def __init__(self):self.pipeline=None
    def initialize(self):
        if self.pipeline is not None:return
        os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
        os.environ['HF_HUB_DISABLE_TELEMETRY']='1';os.environ['OPENCV_IO_ENABLE_OPENEXR']='1'
        import torch
        if not torch.cuda.is_available() or torch.cuda.get_device_properties(0).total_memory<24_000_000_000:
            raise Rejected('CUDA_24GB_REQUIRED')
        upstream=Path(os.environ['TRELLIS_CODE_DIR']).resolve();bundle=Path(os.environ['TRELLIS_BUNDLE_DIR'])
        # The image build applies exactly ONE reviewed MIT DRTK import patch to
        # the immutable Microsoft source. Never patch/download during inference.
        proof=verify_commercial_upstream_patch(upstream,apply=False)
        if proof['revision'] != CODE_REVISION:
            raise Rejected('UPSTREAM_REVISION_CHANGED')
        import importlib.util
        if (importlib.util.find_spec('drtk') is None
                or importlib.util.find_spec('nvdiffrast') is not None
                or importlib.util.find_spec('nvdiffrec_render') is not None):
            raise Rejected('COMMERCIAL_RASTERIZER_BUNDLE_NOT_VERIFIED')
        config=load_bundle(bundle)
        sys.path.insert(0,str(upstream.resolve()))
        from trellis2.pipelines import Trellis2ImageTo3DPipeline,rembg
        rembg.ExplicitMaskOnly=ExplicitMaskOnly
        import tempfile
        with tempfile.TemporaryDirectory(prefix='worldifact-config-') as tmp:
            p=Path(tmp);(p/'pipeline.json').write_text(json.dumps(config))
            pipeline=Trellis2ImageTo3DPipeline.from_pretrained(str(p),config_file='pipeline.json')
        pipeline.cuda();self.pipeline=pipeline
    def __call__(self,reference,mask,job,out,preserve):
        experimental=job.get('revision') in (H100_PRINT_REVISION,GENERIC_REVISION)
        # The new profile fails closed before loading model weights or calling
        # inference. Existing v1/v3 initialization ordering is unchanged.
        gpu_proof=h100_preflight(job) if experimental else None
        self.initialize()
        import numpy as np
        import torch
        import o_voxel
        s=job['settings'];options=inference_options(job)
        quality=job.get('revision') in (QUALITY_REVISION,H100_PRINT_REVISION,GENERIC_REVISION)
        if quality:require_quality_memory(torch.cuda.get_device_properties(0).total_memory)
        image=prepare(reference,mask,1536 if quality else 1024)
        out.mkdir(parents=True,exist_ok=False)
        # Astra plan is recorded as review criteria. This engine's conditioning is
        # image-only: do not pretend description text directly controls its mesh.
        with torch.inference_mode():
            mesh=self.pipeline.run(image,seed=s['seed'],preprocess_image=False,**options)[0]
        arrays={k:getattr(mesh,k).detach().cpu().numpy() for k in ('vertices','faces','coords','attrs')}
        if len(arrays['faces'])<4 or not all(np.isfinite(a).all() for a in arrays.values()):raise Rejected('INVALID_DECODER_OUTPUT')
        if arrays['faces'].min()<0 or arrays['faces'].max()>=len(arrays['vertices']):raise Rejected('INVALID_FACE_INDICES')
        layout={k:[v.start,v.stop,v.step] for k,v in mesh.layout.items()}
        np.savez_compressed(out/'decoder.npz',**arrays)
        origin=mesh.origin.detach().cpu().tolist()
        report={'geometryEngine':MODEL,'codeRevision':CODE_REVISION,'weightsRevision':WEIGHTS_REVISION,
            'sourceSha256':job['reference']['sha256'],'maskSha256':job['mask']['sha256'],
            'rawTriangles':len(arrays['faces']),'decoderSha256':digest(out/'decoder.npz'),
            'origin':origin,'voxelSize':float(mesh.voxel_size),'voxelShape':list(mesh.voxel_shape),'layout':layout,
            **resolution_evidence(s['resolution'],mesh.voxel_size),
            'settings':s.copy(),'inferenceOptions':options,'conditioningImageSize':list(image.size),
            'imageEncoderResolutions':[512,1024] if s['resolution']!=512 else [512],
            'exportGeometryPolicy':'RAW_DECODER_PRESERVED; GLB_SIMPLIFIED_AND_TOPOLOGY_CLEANED',
            'planUsedFor':'REVIEW_CRITERIA_NOT_TEXT_CONDITIONING','printReady':False,'visualAccepted':False}
        if experimental:
            from PIL import Image
            with Image.open(reference) as source_image:reference_dimensions=list(source_image.size)
            report.update(gpu=gpu_proof,
                          **({'printProfile':validate_print_profile(job['printProfile'])} if job.get('revision')==H100_PRINT_REVISION else {'general3DMode':'SINGLE_REFERENCE_IMAGE_CONDITIONING'}),
                          referenceImageDimensions=reference_dimensions,
                          textureEvidence={'status':'PENDING_EXPORT','requestedAtlasSize':8192,
                                           'observed8KDetailClaimed':False})
        (out/'engine.json').write_text(json.dumps(report,indent=2)+'\n')
        preserve(out/'decoder.npz');preserve(out/'engine.json')
        # Native decoder checkpoint is durable before UV baking/simplification.
        mesh.simplify(16777216)
        if experimental:
            from worldifact_drtk_uv import h100_texture_bake
            bake_scope=h100_texture_bake()
        else:bake_scope=nullcontext()
        with bake_scope:
            glb=o_voxel.postprocess.to_glb(vertices=mesh.vertices,faces=mesh.faces,attr_volume=mesh.attrs,
                coords=mesh.coords,attr_layout=mesh.layout,voxel_size=mesh.voxel_size,
                aabb=[[-.5,-.5,-.5],[.5,.5,.5]],decimation_target=s['targetFaces'],
                texture_size=s['textureSize'],remesh=False,verbose=False)
        glb.export(str(out/'original.glb'),extension_webp=False)
        preserve(out/'original.glb')
        if experimental:
            evidence=inspect_glb_textures(out/'original.glb',8192)
            evidence.update(detailOrigin='NATIVE_DECODER_PBR_VOLUME_BAKED_TO_UV_ATLAS',
                            atlasResizedAfterBake=False,sourceSha256=job['reference']['sha256'],
                            referenceImageDimensions=reference_dimensions,
                            conditioningImageSize=list(image.size),
                            imageEncoderResolutions=report['imageEncoderResolutions'],
                            effectiveGeometryResolution=report['effectiveResolution'],
                            geometry8KClaimed=False)
            # Separate create-only proof: do not rewrite the earlier immutable
            # engine checkpoint, which accurately records PENDING_EXPORT.
            (out/'texture-evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
            preserve(out/'texture-evidence.json')
            report['textureEvidence']=evidence
        return report

EXPORT_CHECKPOINTS={'game.glb','source.blend','scene-report.json','qa.initial.json','qa.json'} | {
    kind+'_'+view+'.png' for kind in ('pbr','clay') for view in ('front','three_quarter','side','back')}
H100_MAKE_CHECKPOINTS={'make.glb','make.stl','make.3mf','make.blend'}
H100_EXPORT_CHECKPOINTS=EXPORT_CHECKPOINTS | H100_MAKE_CHECKPOINTS | {'print-qa.json'}

def _stop_process(process):
    if process.poll() is not None:return
    try:os.killpg(process.pid,signal.SIGTERM)
    except ProcessLookupError:
        process.wait(timeout=5);return
    try:process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=5)

def blender(source,out,seconds,preserve=None,profile=None,print_profile=None):
    experimental=profile=='h100_print'
    if profile is not None and (profile not in ('robot','halloween','generic','h100_print') or preserve is None):
        raise Rejected('INVALID_OWNER_EXPORT_PROFILE')
    if experimental:print_profile=validate_print_profile(print_profile)
    elif print_profile is not None:raise Rejected('UNEXPECTED_PRINT_PROFILE')
    binary=Path(os.environ.get('BLENDER_BIN','/opt/blender/blender'))
    if not binary.is_absolute() or not binary.is_file():raise Rejected('BLENDER_RUNTIME_MISSING')
    out.mkdir(parents=True,exist_ok=False)
    command=[str(binary),'--background','--factory-startup','--disable-autoexec','--python-exit-code','3',
        '--threads','2','--python',str(Path(__file__).with_name(
            'blender_print_export.py' if experimental else 'blender_export.py')),'--',str(source),str(out)]
    if preserve is None:
        subprocess.run(command,check=True,timeout=seconds,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return
    command.append('--checkpoint-acks')
    if experimental:command.extend(('--print-profile-json',json.dumps(print_profile,separators=(',',':'))))
    elif profile is not None:command.append('--owner-profile='+profile)
    allowed=H100_EXPORT_CHECKPOINTS if experimental else EXPORT_CHECKPOINTS
    end=time.monotonic()+seconds;done=set();checkpoint_dir=out/'.checkpoints'
    process=subprocess.Popen(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    try:
        while True:
            if time.monotonic()>=end:
                if experimental:raise Rejected('H100_BLENDER_TIMEOUT')
                raise subprocess.TimeoutExpired(command,seconds)
            if checkpoint_dir.exists():
                if checkpoint_dir.is_symlink():raise Rejected('INVALID_EXPORT_CHECKPOINT')
                for marker in sorted(checkpoint_dir.glob('*.ready')):
                    name=marker.name[:-6]
                    if name in done:continue
                    if name not in allowed or marker.is_symlink() or marker.stat().st_size>2048:
                        raise Rejected('INVALID_EXPORT_CHECKPOINT')
                    data=json.loads(marker.read_text());path=out/name
                    if (set(data)!= {'filename','bytes','sha256'} or data['filename']!=name or
                        path.is_symlink() or not path.is_file() or type(data['bytes']) is not int or
                        data['bytes']!=path.stat().st_size or data['sha256']!=digest(path)):
                        raise Rejected('EXPORT_CHECKPOINT_MISMATCH')
                    preserve(path)
                    if time.monotonic()>=end:
                        if experimental:raise Rejected('H100_BLENDER_TIMEOUT')
                        raise subprocess.TimeoutExpired(command,seconds)
                    # Acknowledge only after the durable callback returned. The
                    # renderer cannot proceed to the next expensive stage first.
                    (checkpoint_dir/(name+'.ack')).write_bytes(b'persisted\n')
                    done.add(name)
            result=process.poll()
            if result is not None:
                if result:
                    if experimental:raise _h100_blender_failure(out,result)
                    raise subprocess.CalledProcessError(result,command)
                if experimental:
                    if not (EXPORT_CHECKPOINTS | {'print-qa.json'}).issubset(done):
                        raise Rejected('EXPORT_CHECKPOINTS_MISSING')
                    qa_path=out/'print-qa.json'
                    if qa_path.stat().st_size>262144:raise Rejected('INVALID_PRINT_QA')
                    try:qa=json.loads(qa_path.read_text())
                    except Exception:raise Rejected('INVALID_PRINT_QA') from None
                    if (type(qa) is not dict or qa.get('status') not in ('REVIEW_REQUIRED','REFUSED')
                            or type(qa.get('makeArtifactsExported')) is not bool
                            or any(qa.get(key) is not False for key in
                                   ('printReady','visualAccepted','supplierAccepted'))):
                        raise Rejected('INVALID_PRINT_QA')
                    expected=H100_EXPORT_CHECKPOINTS if qa['makeArtifactsExported'] else EXPORT_CHECKPOINTS | {'print-qa.json'}
                    if done!=expected:raise Rejected('MAKE_EXPORT_GROUP_INCOMPLETE')
                elif done!=EXPORT_CHECKPOINTS:raise Rejected('EXPORT_CHECKPOINTS_MISSING')
                return
            time.sleep(min(.2,max(0,end-time.monotonic())))
    finally:
        _stop_process(process)
