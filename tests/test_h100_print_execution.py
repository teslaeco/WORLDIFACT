"""Offline failure injection for one paid H100/Astra lane; no provider calls.

Provider results and GPU evidence in this file are labeled synthetic test data.
They do not certify a GPU, a texture, a generated model or printable geometry.
"""
import base64
import copy
from datetime import datetime,timezone
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tools.runpod_h100_print import prepare as prep
from tools.runpod_h100_print import execute as worker
from contracts import fingerprint

FIX=json.loads((ROOT/'tests/fixtures/runpod/contract.json').read_text())
NOW=int(datetime(2026,10,17,12,tzinfo=timezone.utc).timestamp())
ENV={'GITHUB_EVENT_NAME':'push','GITHUB_REF':'refs/heads/main','GITHUB_RUN_ATTEMPT':'1',
    'GITHUB_RUN_ID':'987654321','GITHUB_SHA':'c'*40,'GITHUB_REPOSITORY':'teslaeco/WORLDIFACT',
    'H100_PRINT_CONFIRMATION':prep.CONFIRMATION,
    'ARTIFACT_S3_ENDPOINT':'https://'+'a'*32+'.r2.cloudflarestorage.com',
    'ARTIFACT_BUCKET':'offline-fixture-private','ARTIFACT_REGION':'auto',
    'ARTIFACT_ACCESS_KEY_ID':'OFFLINE_NOT_A_CREDENTIAL',
    'ARTIFACT_SECRET_ACCESS_KEY':'OFFLINE_NOT_A_CREDENTIAL'}


class Store:
    def __init__(self):
        self.values={};self.writes=[];self.fail_writes=False;self.fail_reads=False
        self.fail_suffix=None;self.final_errors=[];self.result_reads=0
    def read(self,key,limit):
        if self.fail_reads:raise OSError('OFFLINE_STORAGE_UNAVAILABLE')
        if key.endswith('/result.json') and key in self.values:
            self.result_reads+=1
            if self.final_errors:raise self.final_errors.pop(0)
        raw=self.values.get(key)
        if raw is not None and len(raw)>limit:raise ValueError('OFFLINE_OBJECT_TOO_LARGE')
        return raw
    def create_json(self,key,value):
        if self.fail_writes or self.fail_suffix and key.endswith(self.fail_suffix):
            raise OSError('OFFLINE_STORAGE_UNAVAILABLE')
        if key in self.values:return False
        self.values[key]=json.dumps(value,separators=(',',':')).encode();self.writes.append(key);return True


def configuration():
    cfg=prep.effective_source_config()
    cfg.update(image='ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'a'*64,
        imageSourceCommit='b'*40,imageBuildRunId='123456789',
        imageReceiptSha256='e'*64)
    store=Store();four=io.BytesIO()
    with Image.new('RGB',(128,64),(11,99,201)) as im:im.save(four,format='PNG')
    raw_images={'original-fourview.png':four.getvalue(),
        'reference.png':base64.b64decode(FIX['referenceBase64']),
        'mask.png':base64.b64decode(FIX['maskBase64'])}
    cfg['images']=[]
    for name in prep.IMAGE_NAMES:
        raw=raw_images[name]
        with Image.open(io.BytesIO(raw)) as im:width,height=im.size
        cfg['images'].append({'name':name,'sha256':hashlib.sha256(raw).hexdigest(),
            'bytes':len(raw),'width':width,'height':height})
        store.values[prep.prefix()+name]=raw
    return cfg,store


def image_proof_fixture(root,cfg,refresh=False):
    """Synthetic build metadata only; no image build, native code or GPU calls."""
    maps={}
    for directory,key,names in (
        ('tools/runpod_worker','workerFilesSha256',('fixture.py','engine.py','handler.py','blender_print_export.py')),
        ('tools/runpod_runtime','runtimeFilesSha256',('fixture.py',))):
        paths=[]
        for name in names:
            path=root/directory/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text('# OFFLINE BUILD FIXTURE '+name+'\n');paths.append(path)
        maps[key]={str(path.relative_to(root)):hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    docker=root/'tools/runpod_runtime/Dockerfile';docker.write_text('ENV TORCH_CUDA_ARCH_LIST="9.0"\n')
    receipt={**maps,'image':cfg['image'],'sourceCommit':cfg['imageSourceCommit'],'visibility':'private',
        'cpuImportVerified':True,'bakedWeightFilesVerified':True,'blenderCpuFixturesVerified':True,
        'gpuQualified':False,'photoTo3dTested':False,'cudaArchitecturesRequested':['8.0','9.0'],
        'dockerfileSha256':hashlib.sha256(docker.read_bytes()).hexdigest()}
    refresh_cfg=None
    if refresh:
        recipe=root/'tools/runpod_runtime/Dockerfile.h100-refresh'
        ignore=root/'tools/runpod_runtime/Dockerfile.h100-refresh.dockerignore'
        recipe.write_text('ARG H100_BASE_IMAGE\nFROM ${H100_BASE_IMAGE}\n# OFFLINE FIXTURE\n')
        ignore.write_text('**\n!tools/\n!tools/runpod_worker/\n!tools/runpod_worker/engine.py\n')
        refresh_cfg={'schemaVersion':1,'baseImage':'ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'d'*64,
            'baseImageSourceCommit':prep.REFRESH_BASE_SOURCE,'baseImageBuildRunId':prep.REFRESH_BASE_RUN,
            'baseImageReceiptSha256':'2'*64,'refreshDockerfileSha256':hashlib.sha256(recipe.read_bytes()).hexdigest(),
            'refreshDockerignoreSha256':hashlib.sha256(ignore.read_bytes()).hexdigest(),
            'allowedWorkerChanges':list(prep.REFRESH_WORKER_CHANGES)}
        path=root/prep.IMAGE_REFRESH;path.parent.mkdir();path.write_text(json.dumps(refresh_cfg))
        receipt.update({key:value for key,value in refresh_cfg.items() if key!='schemaVersion'})
        receipt.update(buildMode='H100_REFRESH',refreshConfigSha256=hashlib.sha256(path.read_bytes()).hexdigest())
    proof=root/'receipt.json';proof.write_text(json.dumps(receipt))
    return proof,receipt,refresh_cfg


def response(**changes):
    value={'id':'resp_OFFLINE_H100_NOT_LIVE','status':'completed','model':'gpt-6-astra',
        'usage':{'input_tokens':18000,'output_tokens':800,'total_tokens':18800},
        'output':[{'type':'message','content':[{'type':'output_text',
            'text':json.dumps({**FIX['job']['plan'],'subject':'robot'})}]}]}
    return {**value,**changes}


def prepare_fixture(cfg,store):
    def api(path,_):return {'input_tokens':18000} if path.endswith('input_tokens') else response()
    return prep.prepare(store,cfg,ENV,wall=lambda:NOW,api=api)


class Clock:
    def __init__(self):self.now=0
    def __call__(self):return self.now
    def sleep(self,seconds):self.now+=seconds


def synthetic_output(store,cfg,job,make=False):
    """Consistent small receipt fixture; actual large artifact checks are later."""
    p=prep.prefix();files={name:b'OFFLINE_ARTIFACT_FIXTURE_NOT_GENERATED_GEOMETRY' for name in
        worker.BASE_ARTIFACT_NAMES | (worker.MAKE_ARTIFACT_NAMES if make else set())}
    gpu={'name':'NVIDIA H100 OFFLINE_PROVIDER_FIXTURE','vramBytes':80_000_000_000,
        'computeCapability':[9,0],'source':'CUDA_RUNTIME_QUERY','torch':'OFFLINE_FIXTURE','cudaBuild':'12.4',
        'configuredImage':cfg['image'],'kernelPreflight':{'status':'PASS','fixtureOnly':True},
        'imageIdentitySource':'OPERATOR_CONFIGURATION_REQUIRES_PROVIDER_READBACK'}
    texture={'status':'VERIFIED_EXPORTED_TEXTURE_DIMENSIONS','expectedWidth':8192,'expectedHeight':8192,
        'sourceSha256':job['reference']['sha256'],'detailOrigin':'NATIVE_DECODER_PBR_VOLUME_BAKED_TO_UV_ATLAS',
        'atlasResizedAfterBake':False,'geometry8KClaimed':False,'observed8KDetailClaimed':False,
        'glbSha256':hashlib.sha256(files['raw/original.glb']).hexdigest(),
        'images':[{'width':8192,'height':8192,'decoded':True,'roles':['baseColor'],'fixtureOnly':True}]}
    game_texture={**texture,'glbSha256':hashlib.sha256(files['outputs/game.glb']).hexdigest(),
        'detailOrigin':'REQUIRES_ENGINE_PROVENANCE; DIMENSIONS_ALONE_DO_NOT_PROVE_NATIVE_DETAIL'}
    print_qa={'status':'REVIEW_REQUIRED' if make else 'REFUSED','makeArtifactsExported':make,
        'printReady':False,'visualAccepted':False,'supplierAccepted':False}
    for name,value in {'raw/engine.json':{'gpu':gpu,'sourceSha256':job['reference']['sha256'],
        'textureEvidence':{'status':'PENDING_EXPORT'}},'raw/texture-evidence.json':texture,
        'outputs/print-qa.json':print_qa}.items():
        files[name]=json.dumps(value,separators=(',',':')).encode()
    artifacts=[]
    for name,raw in sorted(files.items()):
        store.values[p+name]=raw
        artifacts.append({'key':p+name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),
            'mime':'application/json' if name.endswith('.json') else 'application/octet-stream'})
    return {'state':'REVIEW_REQUIRED','revision':prep.H100_PRINT_REVISION,'jobId':prep.JOB_ID,
        'fingerprint':fingerprint(job),'inferenceAttempts':1,'geometryEngine':'microsoft/TRELLIS.2-4B',
        'referenceSha256':job['reference']['sha256'],'planner':job['planner'],'printProfile':cfg['printProfile'],
        'experiment':'H100_PRINT_V1','printReady':False,'visualAccepted':False,'supplierAccepted':False,
        'slicerVerified':False,'physicalPrintVerified':False,'makeArtifactsExported':make,
        'makeStatus':print_qa['status'],'gpuEvidence':gpu,'textureEvidence':texture,
        'gameTextureEvidence':game_texture,'artifacts':artifacts}


class Provider:
    def __init__(self,store,cfg):
        self.store=store;self.cfg=cfg;self.calls=[];self.created=None;self.deleted=False;self.output=None
        self.create_ambiguous=False;self.run_ambiguous=False;self.delete_ambiguous=False
        self.no_result=False;self.always_running=False;self.fail_poll=False;self.fail_storage_after_create=False
        self.price=4.79;self.pool='ADA_80_PRO';self.name='NVIDIA H100 80GB HBM3';self.memory=80
        self.pods=[];self.volumes=[];self.busy_old=False;self.extra_endpoints=[]
        self.response_mutation=None;self.output_mutation=None;self.make=False;self.submission=None
    def request(self,origin,method,path,body=None):
        self.calls.append((origin,method,path))
        if path=='/v2/serverless' and method=='GET':
            entries=[{'id':worker.PREVIOUS_ENDPOINT,'name':'WORLDIFACT-3D-FLEX','workers':{'min':0}}]
            if self.created and not self.deleted:entries.append(copy.deepcopy(self.created))
            return {'endpoints':entries+self.extra_endpoints,'pagination':{'hasNextPage':False}}
        if path=='/v2/pods':return {'pods':self.pods,'pagination':{'hasNextPage':False}}
        if path=='/v2/network-volumes':return {'networkVolumes':self.volumes,'pagination':{'hasNextPage':False}}
        if path=='/v2/'+worker.PREVIOUS_ENDPOINT+'/health':
            return {'jobs':{'inQueue':int(self.busy_old),'inProgress':0},'workers':{'idle':1}}
        if path.startswith('/v2/catalog/gpus'):
            return {'gpus':[{'name':self.name,'memory':self.memory,'pool':self.pool,
                'price':{'serverless':self.price},'availability':'HIGH'}]}
        if path=='/v2/serverless' and method=='POST':
            self.created={**copy.deepcopy(body),'id':'h100_owned_fixture'}
            if self.fail_storage_after_create:self.store.fail_writes=True
            if self.create_ambiguous:raise worker.Refused('PROVIDER_WRITE_RESULT_UNKNOWN')
            answer=copy.deepcopy(self.created)
            if self.response_mutation:self.response_mutation(answer)
            return answer
        if path=='/v2/serverless/h100_owned_fixture':
            if method=='GET':return None if self.deleted else copy.deepcopy(self.created)
            if method=='DELETE':
                self.deleted=True
                if self.delete_ambiguous:raise worker.Refused('PROVIDER_WRITE_RESULT_UNKNOWN')
                return None
        if path=='/v2/h100_owned_fixture/run':
            self.submission=copy.deepcopy(body)
            if self.run_ambiguous:raise worker.Refused('PROVIDER_WRITE_RESULT_UNKNOWN')
            self.output=synthetic_output(self.store,self.cfg,body['input'],self.make)
            if self.output_mutation:self.output_mutation(self.output)
            if not self.no_result:self.store.create_json(prep.prefix()+'result.json',self.output)
            return {'id':'h100_provider_fixture'}
        if path=='/v2/h100_owned_fixture/status/h100_provider_fixture':
            if self.fail_poll:raise worker.Refused('PROVIDER_READ_FAILED')
            if self.always_running:return {'status':'IN_PROGRESS'}
            return {'status':'COMPLETED','output':self.output,'executionTime':400000,'delayTime':100}
        raise AssertionError('UNEXPECTED_OFFLINE_PROVIDER_CALL:'+method+' '+path)
    def count(self,method,suffix):return sum(m==method and p.endswith(suffix) for _,m,p in self.calls)


class PreparationTests(unittest.TestCase):
    def setUp(self):self.cfg,self.store=configuration()
    def test_exact_two_images_strong_prompt_high_reasoning_and_one_cost_bounded_call(self):
        calls=[]
        def api(path,body):
            calls.append((path,body))
            if path.endswith('input_tokens'):return {'input_tokens':18000}
            claim=prep.read_json(self.store,prep.prefix()+'astra-dispatch-claim.json')
            self.assertEqual(body['reasoning'],{'effort':'high'})
            self.assertEqual(body['max_output_tokens'],5866)
            self.assertEqual(claim['maxMicroUsd'],799950)
            self.assertEqual(claim['promptSha256'],prep.prompt_text()[1])
            self.assertEqual(claim['reviewManifestSha256'],self.cfg['reviewManifestSha256'])
            self.assertEqual(claim['printProfile'],prep.REVIEWED_PRINT_PROFILE)
            self.assertFalse(body['store']);self.assertEqual(body['service_tier'],'default')
            content=body['input'][0]['content'];images=[x for x in content if x['type']=='input_image']
            self.assertEqual(len(images),2)
            for image,name in zip(images,('original-fourview.png','reference.png')):
                self.assertEqual(base64.b64decode(image['image_url'].split(',',1)[1]),self.store.values[prep.prefix()+name])
            self.assertIn(prep.prompt_text()[0],content[0]['text'])
            self.assertTrue(body['text']['format']['strict'])
            return response()
        job=prep.prepare(self.store,self.cfg,ENV,wall=lambda:NOW,api=api)
        self.assertEqual([x[0] for x in calls],['/responses/input_tokens','/responses'])
        self.assertEqual(job['settings'],prep.SETTINGS);self.assertEqual(job['printProfile'],self.cfg['printProfile'])
        self.assertEqual(prep.prepare(self.store,self.cfg,ENV,wall=lambda:NOW,api=lambda *_:self.fail('Paid retry')),job)
        self.assertEqual(prep.read_json(self.store,prep.prefix()+'astra-review-receipt.json')['promptSha256'],prep.prompt_text()[1])
        review=prep.read_json(self.store,prep.prefix()+'astra-review-receipt.json')
        self.assertEqual(review['reviewManifestSha256'],self.cfg['reviewManifestSha256'])
        self.assertEqual(review['printProfile'],prep.REVIEWED_PRINT_PROFILE)
    def test_all_source_bytes_are_checked_before_any_api_call(self):
        for name in prep.IMAGE_NAMES:
            cfg,store=configuration();store.values[prep.prefix()+name]+=b'changed'
            with self.subTest(name=name),self.assertRaisesRegex(worker.Refused,'SOURCE_BYTES_CHANGED'):
                prep.prepare(store,cfg,ENV,wall=lambda:NOW,api=lambda *_:self.fail('Source verification bypass'))
    def test_excessive_noninteger_or_invalid_token_count_never_creates_paid_claim(self):
        for count in (True,0,-1,18001,1.5):
            cfg,store=configuration();calls=[]
            def api(path,_):calls.append(path);return {'input_tokens':count}
            with self.subTest(count=count),self.assertRaisesRegex(worker.Refused,'ASTRA_INPUT_TOKEN_LIMIT'):
                prep.prepare(store,cfg,ENV,wall=lambda:NOW,api=api)
            self.assertEqual(calls,['/responses/input_tokens']);self.assertEqual(store.writes,[])
    def test_ambiguous_paid_response_is_not_repeated(self):
        calls=[]
        def api(path,_):
            calls.append(path)
            if path.endswith('input_tokens'):return {'input_tokens':1500}
            raise TimeoutError('OFFLINE_AMBIGUOUS_PAID_RESPONSE')
        with self.assertRaises(TimeoutError):prep.prepare(self.store,self.cfg,ENV,wall=lambda:NOW,api=api)
        with self.assertRaisesRegex(worker.Refused,'ASTRA_RESULT_UNKNOWN_NO_PAID_RETRY'):
            prep.prepare(self.store,self.cfg,ENV,wall=lambda:NOW,api=lambda *_:self.fail('Paid retry'))
        self.assertEqual(calls,['/responses/input_tokens','/responses'])
    def test_saved_response_recovers_without_regeneration_and_binds_image_and_prompt(self):
        self.store.fail_suffix='prepared-job.json'
        with self.assertRaises(OSError):prepare_fixture(self.cfg,self.store)
        self.store.fail_suffix=None
        result=prep.prepare(self.store,self.cfg,ENV,wall=lambda:NOW,api=lambda *_:self.fail('Saved response repeated'))
        self.assertEqual(result['planner']['responseId'],'resp_OFFLINE_H100_NOT_LIVE')
        for key in ('imageReceiptSha256','image','reviewManifestSha256'):
            changed=copy.deepcopy(self.cfg);changed[key]=('f'*64 if key!='image' else
                'ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'f'*64)
            with self.assertRaisesRegex(worker.Refused,'ASTRA_CLAIM_SOURCE_OR_IMAGE_CHANGED'):
                prep.prepare(self.store,changed,ENV,wall=lambda:NOW,api=lambda *_:self.fail('Image changed'))
        with patch.object(prep,'prompt_text',return_value=('OFFLINE_CHANGED_PROMPT','f'*64)):
            with self.assertRaisesRegex(worker.Refused,'ASTRA_CLAIM_SOURCE_OR_IMAGE_CHANGED'):
                prep.prepare(self.store,self.cfg,ENV,wall=lambda:NOW,api=lambda *_:self.fail('Prompt changed'))
    def test_initial_weaker_profile_cannot_reach_astra(self):
        for field,value in (('minWallMm',1.8),('minFeatureMm',1.2),('clearanceMm',.3)):
            cfg,store=configuration();cfg['printProfile'][field]=value
            with self.subTest(field=field),self.assertRaisesRegex(worker.Refused,'H100_REVIEWED_PRINT_PROFILE_REQUIRED'):
                prep.prepare(store,cfg,ENV,wall=lambda:NOW,api=lambda *_:self.fail('Weaker B2B profile'))
            self.assertEqual(store.writes,[])
    def test_incomplete_response_is_saved_but_cannot_launch_or_be_repeated(self):
        def api(path,_):return {'input_tokens':1500} if path.endswith('input_tokens') else response(status='incomplete')
        with self.assertRaisesRegex(worker.Refused,'PLANNER_FAILED_NO_RETRY'):
            prep.prepare(self.store,self.cfg,ENV,wall=lambda:NOW,api=api)
        self.assertIn(prep.prefix()+'astra-response.json',self.store.values)
        self.assertNotIn(prep.prefix()+'prepared-job.json',self.store.values)
        with self.assertRaisesRegex(worker.Refused,'PLANNER_FAILED_NO_RETRY'):
            prep.prepare(self.store,self.cfg,ENV,wall=lambda:NOW,api=lambda *_:self.fail('Failed plan repeated'))
    def test_prepared_plan_and_response_id_cannot_diverge_from_saved_astra_response(self):
        prepare_fixture(self.cfg,self.store)
        key=prep.prefix()+'prepared-job.json';job=prep.read_json(self.store,key)
        job['planner']['responseId']='resp_OFFLINE_CHANGED_ID'
        self.store.values[key]=json.dumps(job).encode()
        with self.assertRaisesRegex(worker.Refused,'PREPARED_JOB_SOURCE_OR_PROFILE_CHANGED'):
            prep.prepare(self.store,self.cfg,ENV,wall=lambda:NOW,api=lambda *_:self.fail('Changed saved plan'))


class ActivationTests(unittest.TestCase):
    def test_source_manifest_is_inert_and_activation_binds_exact_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/'source.json';run=Path(temp)/'run.json';review=Path(temp)/'review.json'
            source.write_bytes(prep.CONFIG.read_bytes())
            review.write_bytes(prep.REVIEW.read_bytes())
            with self.assertRaisesRegex(worker.Refused,'H100_RUN_ACTIVATION_REQUIRED'):
                prep.config(source,run,review_path=review,now=NOW)
            activation={'id':prep.BATCH,'sourceManifestSha256':hashlib.sha256(source.read_bytes()).hexdigest(),
                'reviewManifestSha256':hashlib.sha256(review.read_bytes()).hexdigest(),
                'image':'ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'a'*64,
                'imageSourceCommit':'b'*40,'imageBuildRunId':'123456789','enabled':True}
            run.write_text(json.dumps(activation))
            cfg=prep.config(source,run,review_path=review,now=NOW)
            self.assertEqual(cfg['jobId'],prep.JOB_ID)
            self.assertEqual(cfg['printProfile'],prep.REVIEWED_PRINT_PROFILE)
            self.assertEqual(json.loads(source.read_bytes())['printProfile']['minWallMm'],1.8)
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),prep.FROZEN_SOURCE_SHA256)
            self.assertIsNone(prep.effective_source_config(source,review)['image'])
            review.write_bytes(review.read_bytes()+b'\n')
            with self.assertRaisesRegex(worker.Refused,'ACTIVATION_REVIEW_MANIFEST_MISMATCH'):
                prep.config(source,run,review_path=review,now=NOW)
            review.write_bytes(prep.REVIEW.read_bytes())
            source.write_bytes(source.read_bytes()+b'\n')
            with self.assertRaisesRegex(worker.Refused,'FROZEN_SOURCE_MANIFEST_CHANGED'):
                prep.config(source,run,review_path=review,now=NOW)
    def test_review_cannot_substitute_reference_weaken_profile_or_assert_approval(self):
        original=json.loads(prep.REVIEW.read_bytes())
        mutations=(
            ('sourceManifestSha256',None,'a'*64,'H100_REVIEW_SOURCE_BINDING_CHANGED'),
            ('referenceConfirmation','canonicalSourceSha256','a'*64,'H100_REFERENCE_CONFIRMATION_CHANGED'),
            ('referenceConfirmation','attachmentSha256','a'*64,'H100_REFERENCE_CONFIRMATION_CHANGED'),
            ('referenceConfirmation','decodedRgbaSha256','a'*64,'H100_REFERENCE_CONFIRMATION_CHANGED'),
            ('referenceConfirmation','width',1447,'H100_REFERENCE_CONFIRMATION_CHANGED'),
            ('referenceConfirmation','decodedPixelsEqual',False,'H100_REFERENCE_CONFIRMATION_CHANGED'),
            ('referenceConfirmation','allAlphaOpaque',False,'H100_REFERENCE_CONFIRMATION_CHANGED'),
            ('referenceConfirmation','sourcePixelsModified',True,'H100_REFERENCE_CONFIRMATION_CHANGED'),
            ('printProfile','minWallMm',1.8,'H100_REVIEWED_PRINT_PROFILE_REQUIRED'),
            ('printProfile','minFeatureMm',1.2,'H100_REVIEWED_PRINT_PROFILE_REQUIRED'),
            ('printProfile','clearanceMm',.3,'H100_REVIEWED_PRINT_PROFILE_REQUIRED'),
            ('supplierAccepted',None,True,'H100_REVIEW_APPROVAL_FLAGS_INVALID'))
        with tempfile.TemporaryDirectory() as temp:
            review=Path(temp)/'review.json'
            with self.assertRaisesRegex(worker.Refused,'H100_REVIEW_MANIFEST_REQUIRED'):
                prep.effective_source_config(review_path=review)
            for group,key,value,code in mutations:
                changed=copy.deepcopy(original)
                if key is None:changed[group]=value
                else:changed[group][key]=value
                review.write_text(json.dumps(changed))
                with self.subTest(group=group,key=key),self.assertRaisesRegex(worker.Refused,code):
                    prep.effective_source_config(review_path=review)
    def test_image_receipt_requires_sm90_private_image_and_current_source_hashes(self):
        cfg,_=configuration()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);proof,receipt,_=image_proof_fixture(root,cfg)
            self.assertEqual(len(prep.verify_image_proof(cfg,proof,root)),64)
            for value in (None,False,1,'true'):
                with self.subTest(blenderCpuFixturesVerified=value):
                    candidate=dict(receipt)
                    if value is None:candidate.pop('blenderCpuFixturesVerified')
                    else:candidate['blenderCpuFixturesVerified']=value
                    proof.write_text(json.dumps(candidate))
                    with self.assertRaisesRegex(worker.Refused,'H100_IMAGE_PROVENANCE_MISMATCH'):
                        prep.verify_image_proof(cfg,proof,root)
            proof.write_text(json.dumps(receipt))
            (root/'tools/runpod_worker/fixture.py').write_text('# CHANGED\n')
            with self.assertRaisesRegex(worker.Refused,'H100_BAKED_SOURCE_BYTES_CHANGED'):prep.verify_image_proof(cfg,proof,root)
    def test_refresh_requires_explicit_config_and_cannot_fall_back_to_full_receipt(self):
        cfg,_=configuration()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);proof,receipt,_=image_proof_fixture(root,cfg,refresh=True)
            self.assertEqual(prep.verify_image_proof(cfg,proof,root),hashlib.sha256(proof.read_bytes()).hexdigest())
            path=root/prep.IMAGE_REFRESH;raw=path.read_bytes();path.unlink()
            with self.assertRaisesRegex(worker.Refused,'H100_REFRESH_CONFIG_REQUIRED'):
                prep.verify_image_proof(cfg,proof,root)
            path.write_bytes(raw)
            full={key:value for key,value in receipt.items()
                if key not in (prep.REFRESH_FIELDS-{'schemaVersion'})|{'buildMode','refreshConfigSha256'}}
            proof.write_text(json.dumps(full))
            with self.assertRaisesRegex(worker.Refused,'H100_REFRESH_IMAGE_REQUIRED'):
                prep.verify_image_proof(cfg,proof,root)
    def test_refresh_receipt_binds_every_base_and_recipe_field_and_raw_config_bytes(self):
        cfg,_=configuration()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);proof,receipt,_=image_proof_fixture(root,cfg,refresh=True)
            for key,value in (
                ('refreshConfigSha256','0'*64),('baseImage','ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'f'*64),
                ('baseImageSourceCommit','f'*40),('baseImageBuildRunId','123'),
                ('baseImageReceiptSha256','f'*64),('refreshDockerfileSha256','f'*64),
                ('refreshDockerignoreSha256','f'*64),('allowedWorkerChanges',[])):
                proof.write_text(json.dumps({**receipt,key:value}))
                with self.subTest(field=key),self.assertRaisesRegex(worker.Refused,'H100_REFRESH_CONFIG_BINDING_CHANGED'):
                    prep.verify_image_proof(cfg,proof,root)
            proof.write_text(json.dumps(receipt));path=root/prep.IMAGE_REFRESH
            path.write_bytes(path.read_bytes()+b'\n')
            with self.assertRaisesRegex(worker.Refused,'H100_REFRESH_CONFIG_BINDING_CHANGED'):
                prep.verify_image_proof(cfg,proof,root)
    def test_refresh_configuration_cannot_expand_scope_or_substitute_the_first_build(self):
        cfg,_=configuration()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);proof,receipt,refresh=image_proof_fixture(root,cfg,refresh=True)
            for key,value,code in (
                ('schemaVersion',True,'H100_REFRESH_CONFIG_INVALID'),
                ('extra',True,'H100_REFRESH_CONFIG_INVALID'),
                ('baseImage','ghcr.io/teslaeco/worldifact-runpod3d:latest','H100_REFRESH_CONFIG_INVALID'),
                ('baseImageReceiptSha256','not-a-hash','H100_REFRESH_CONFIG_INVALID'),
                ('baseImageSourceCommit','f'*40,'H100_REFRESH_FIRST_BUILD_REQUIRED'),
                ('baseImageBuildRunId','123','H100_REFRESH_FIRST_BUILD_REQUIRED'),
                ('allowedWorkerChanges',prep.REFRESH_WORKER_CHANGES+['tools/runpod_worker/contracts.py'],
                    'H100_REFRESH_EXACT_WORKER_SCOPE_REQUIRED')):
                changed={**refresh,key:value};path=root/prep.IMAGE_REFRESH;path.write_text(json.dumps(changed))
                candidate={**receipt,**{name:value for name,value in changed.items() if name!='schemaVersion'},
                    'refreshConfigSha256':hashlib.sha256(path.read_bytes()).hexdigest()}
                proof.write_text(json.dumps(candidate))
                with self.subTest(field=key),self.assertRaisesRegex(worker.Refused,code):
                    prep.verify_image_proof(cfg,proof,root)
    def test_refresh_still_checks_both_recipes_and_all_baked_sources(self):
        cfg,_=configuration()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);proof,_,_=image_proof_fixture(root,cfg,refresh=True)
            for name,code in (
                ('tools/runpod_runtime/Dockerfile.h100-refresh','H100_REFRESH_RECIPE_CHANGED'),
                ('tools/runpod_runtime/Dockerfile.h100-refresh.dockerignore','H100_REFRESH_RECIPE_CHANGED'),
                ('tools/runpod_runtime/Dockerfile','H100_BUILD_DOCKERFILE_CHANGED'),
                ('tools/runpod_worker/handler.py','H100_BAKED_SOURCE_BYTES_CHANGED'),
                ('tools/runpod_runtime/fixture.py','H100_BAKED_SOURCE_BYTES_CHANGED')):
                path=root/name;raw=path.read_bytes();path.write_bytes(raw+b'# CHANGED\n')
                with self.subTest(path=name),self.assertRaisesRegex(worker.Refused,code):
                    prep.verify_image_proof(cfg,proof,root)
                path.write_bytes(raw)
    def test_original_base_cannot_masquerade_as_refreshed_final_image(self):
        cfg,_=configuration()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);proof,receipt,refresh=image_proof_fixture(root,cfg,refresh=True)
            for key,base in (('image','baseImage'),('imageSourceCommit','baseImageSourceCommit'),
                    ('imageBuildRunId','baseImageBuildRunId')):
                changed={**cfg,key:refresh[base]}
                proof.write_text(json.dumps({**receipt,'image':changed['image'],'sourceCommit':changed['imageSourceCommit']}))
                with self.subTest(field=key),self.assertRaisesRegex(worker.Refused,'H100_REFRESH_BASE_CANNOT_BE_FINAL_IMAGE'):
                    prep.verify_image_proof(changed,proof,root)
    def test_paid_trigger_requires_new_activation_addition_in_exact_push_history(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            def git(*args):return subprocess.check_output(['git',*args],cwd=root,text=True,stderr=subprocess.DEVNULL).strip()
            git('init');git('config','user.name','Offline Test');git('config','user.email','offline@example.invalid')
            (root/'source.txt').write_text('OFFLINE\n');git('add','source.txt');git('commit','-m','fixture base')
            before=git('rev-parse','HEAD');relative='ops/RUNPOD_H100_PRINT_RUN_20261017.json'
            (root/relative).parent.mkdir();(root/relative).write_text('{}\n');git('add',relative);git('commit','-m','fixture activation')
            after=git('rev-parse','HEAD');event=root/'event.json';event.write_text(json.dumps({'before':before,'after':after}))
            environment={**ENV,'GITHUB_SHA':after,'GITHUB_EVENT_PATH':str(event)}
            prep.new_activation_push(environment,root)
            (root/relative).write_text('{"changed":true}\n');git('add',relative);git('commit','-m','fixture change')
            environment['GITHUB_SHA']=git('rev-parse','HEAD');event.write_text(json.dumps({'before':after,'after':environment['GITHUB_SHA']}))
            with self.assertRaisesRegex(worker.Refused,'H100_ACTIVATION_ALREADY_EXISTED'):prep.new_activation_push(environment,root)


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.cfg,self.store=configuration();prepare_fixture(self.cfg,self.store)
        self.api=Provider(self.store,self.cfg);self.clock=Clock()
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'state.json'
    def run_job(self,environment=None):
        return worker.execute(self.store,self.cfg,self.api,environment or ENV,clock=self.clock,
            wall=lambda:NOW,sleep=self.clock.sleep,state_path=self.path)
    def test_one_h100_request_bound_env_evidence_and_cleanup_on_diagnostic_success(self):
        result=self.run_job()
        self.assertEqual(result['status'],'EXPORTED_REVIEW_REQUIRED');self.assertEqual(result['artifactCount'],18)
        self.assertEqual(result['makeStatus'],'REFUSED');self.assertFalse(result['makeArtifactsExported'])
        self.assertFalse(result['largeArtifactBytesVerified']);self.assertTrue(result['cleanup']['deleted'])
        self.assertEqual(self.api.count('POST','/serverless'),1);self.assertEqual(self.api.count('POST','/run'),1)
        self.assertEqual(self.api.count('DELETE','h100_owned_fixture'),1)
        self.assertEqual(self.api.created['gpu'],{'pools':['ADA_80_PRO'],'count':1,'minCudaVersion':'12.4'})
        self.assertEqual(self.api.created['workers'],{'min':0,'max':1,'idleTimeout':5})
        self.assertEqual(self.api.created['mounts'],{'network':[],'global':[]});self.assertEqual(self.api.created['disk'],100)
        self.assertEqual(self.api.created['env']['WORLDIFACT_H100_PRINT_JOB_ID'],prep.JOB_ID)
        self.assertEqual(self.api.created['env']['WORLDIFACT_H100_PRINT_IMAGE'],self.cfg['image'])
        self.assertNotIn('OPENAI_API_KEY',self.api.created['env']);self.assertNotIn('HF_TOKEN',self.api.created['env'])
        self.assertEqual(self.api.submission['policy'],{'executionTimeout':1800000,'ttl':2400000})
        self.assertEqual(self.api.submission['input']['printProfile'],prep.REVIEWED_PRINT_PROFILE)
        for proof in (result,prep.read_json(self.store,prep.prefix()+'operator-run-claim.json')):
            self.assertEqual(proof['reviewManifestSha256'],self.cfg['reviewManifestSha256'])
            self.assertEqual(proof['sourceManifestSha256'],prep.FROZEN_SOURCE_SHA256)
            self.assertEqual(proof['printProfile'],prep.REVIEWED_PRINT_PROFILE)
        dispatch=prep.read_json(self.store,prep.prefix()+'operator-dispatch-claim.json')
        self.assertEqual(dispatch['reviewManifestSha256'],self.cfg['reviewManifestSha256'])
        self.assertLessEqual(result['gpu']['modeledExposureMicroUsd'],4000000)
        self.assertIn(prep.prefix()+'operator-cleanup.json',self.store.values)
        with self.assertRaisesRegex(worker.Refused,'H100_JOB_ALREADY_CONSUMED_RECONCILE_ONLY'):self.run_job()
        self.assertEqual(self.api.count('POST','/run'),1)
    def test_complete_optional_make_group_has_22_files_and_still_requires_review(self):
        self.api.make=True;result=self.run_job()
        self.assertEqual(result['artifactCount'],22);self.assertEqual(result['makeStatus'],'REVIEW_REQUIRED')
        self.assertTrue(result['makeArtifactsExported']);self.assertFalse(self.api.output['printReady'])
    def test_price_pool_memory_identity_and_existing_resources_refuse_before_create(self):
        mutations=(('price',6),('price',float('nan')),('pool','AMPERE_80'),('pool','HOPPER_80'),('name','NVIDIA H200'),
            ('memory',48),('pods',[{'id':'OFFLINE_EXISTING'}]),('volumes',[{'id':'OFFLINE_EXISTING'}]),('busy_old',True))
        for field,value in mutations:
            cfg,store=configuration();prepare_fixture(cfg,store);api=Provider(store,cfg);setattr(api,field,value)
            with self.subTest(field=field),self.assertRaises(worker.Refused):
                worker.execute(store,cfg,api,ENV,wall=lambda:NOW,state_path=self.path)
            self.assertEqual(api.count('POST','/serverless'),0)
    def test_untrusted_rerun_and_changed_source_cannot_mutate_provider(self):
        for key,value in [('GITHUB_RUN_ATTEMPT','2'),('GITHUB_REF','refs/heads/feature'),
                ('GITHUB_EVENT_NAME','workflow_dispatch'),('H100_PRINT_CONFIRMATION','wrong')]:
            with self.assertRaises(worker.Refused):self.run_job({**ENV,key:value})
        self.store.values[prep.prefix()+'original-fourview.png']+=b'changed'
        with self.assertRaisesRegex(worker.Refused,'SOURCE_BYTES_CHANGED'):self.run_job()
        self.assertEqual(self.api.calls,[])
    def test_changed_astra_review_binding_cannot_create_an_endpoint(self):
        key=prep.prefix()+'astra-dispatch-claim.json'
        claim=prep.read_json(self.store,key);claim['reviewManifestSha256']='f'*64
        self.store.values[key]=json.dumps(claim).encode()
        with self.assertRaisesRegex(worker.Refused,'ASTRA_SOURCE_BOUND_CLAIM_REQUIRED'):
            self.run_job()
        self.assertEqual(self.api.calls,[])
    def test_endpoint_readback_must_confirm_h100_context_before_paid_dispatch(self):
        self.api.response_mutation=lambda endpoint:endpoint['env'].pop('WORLDIFACT_H100_PRINT_IMAGE')
        result=self.run_job()
        self.assertEqual(result['failure'],'H100_ENDPOINT_CONTEXT_READBACK_MISMATCH')
        self.assertEqual(self.api.count('POST','/run'),0);self.assertTrue(self.api.deleted)
    def test_ambiguous_create_or_submission_is_not_retried_and_is_cleaned(self):
        for field in ('create_ambiguous','run_ambiguous'):
            cfg,store=configuration();prepare_fixture(cfg,store);api=Provider(store,cfg);setattr(api,field,True)
            result=worker.execute(store,cfg,api,ENV,clock=self.clock,wall=lambda:NOW,sleep=self.clock.sleep,state_path=self.path)
            self.assertEqual(result['status'],'FAILED_RECONCILE');self.assertTrue(result['cleanup']['deleted'])
            self.assertEqual(api.count('POST','/serverless'),1);self.assertLessEqual(api.count('POST','/run'),1)
    def test_missing_gpu_texture_or_make_group_evidence_is_not_export_success(self):
        mutations=(lambda output:output.update(gpuEvidence=None),
            lambda output:output['textureEvidence'].update(expectedWidth=4096),
            lambda output:output['gameTextureEvidence'].update(glbSha256='0'*64),
            lambda output:output.update(printReady=True),
            lambda output:output['artifacts'].pop())
        for mutation in mutations:
            cfg,store=configuration();prepare_fixture(cfg,store);api=Provider(store,cfg);api.output_mutation=mutation
            result=worker.execute(store,cfg,api,ENV,wall=lambda:NOW,state_path=self.path)
            self.assertEqual(result['status'],'FAILED_RECONCILE');self.assertTrue(api.deleted)
    def test_missing_or_tampered_durable_result_never_repeats_inference(self):
        self.api.no_result=True;result=self.run_job()
        self.assertEqual(result['failure'],'DURABLE_RESULT_MISMATCH');self.assertTrue(self.api.deleted)
        self.assertEqual(self.api.count('POST','/run'),1)
    def test_transient_final_read_timeout_is_read_only_and_still_cleans_up(self):
        self.store.final_errors=[OSError('OFFLINE_READ_TIMEOUT')]
        result=self.run_job()
        self.assertEqual(result['status'],'EXPORTED_REVIEW_REQUIRED');self.assertEqual(self.store.result_reads,2)
        self.assertEqual(self.api.count('POST','/run'),1);self.assertTrue(self.api.deleted)
    def test_poll_failure_wall_limit_and_storage_outage_cannot_skip_cleanup(self):
        for field in ('fail_poll','always_running','fail_storage_after_create'):
            cfg,store=configuration();prepare_fixture(cfg,store);api=Provider(store,cfg);setattr(api,field,True)
            clock=Clock()
            result=worker.execute(store,cfg,api,ENV,clock=clock,wall=lambda:NOW,sleep=clock.sleep,state_path=self.path)
            self.assertEqual(result['status'],'FAILED_RECONCILE');self.assertTrue(api.deleted)
            self.assertLessEqual(clock.now,worker.WALL_SECONDS+120)
    def test_ambiguous_delete_is_followed_by_readback_without_second_delete(self):
        self.api.delete_ambiguous=True;result=self.run_job()
        self.assertTrue(result['cleanup']['deleted']);self.assertTrue(result['cleanup']['deleteResponseAmbiguous'])
        self.assertEqual(self.api.count('DELETE','h100_owned_fixture'),1)
    def test_independent_cleanup_handles_storage_outage_but_refuses_wrong_owner(self):
        gpu={'pool':'ADA_80_PRO'};planned=worker.endpoint_plan(self.cfg,gpu,ENV,ENV['GITHUB_RUN_ID'])
        self.api.created={**planned,'id':'h100_owned_fixture'};self.store.fail_reads=True;self.store.fail_writes=True
        result=worker.cleanup_only(self.store,self.cfg,self.api,{**ENV,'GITHUB_RUN_ATTEMPT':'2'},
            state_path=self.path,clock=self.clock,sleep=self.clock.sleep)
        self.assertTrue(result['deleted']);self.assertEqual(self.api.count('POST','/run'),0)
        self.api.deleted=False;self.api.created['env']['WORLDIFACT_H100_PRINT_JOB_ID']='wrong'
        with self.assertRaisesRegex(worker.Refused,'AMBIGUOUS_H100_ENDPOINT_OWNERSHIP'):
            worker.cleanup_only(self.store,self.cfg,self.api,ENV,state_path=self.path,clock=self.clock,sleep=self.clock.sleep)
        self.assertEqual(self.api.count('DELETE','h100_owned_fixture'),1)
    def test_cleanup_without_creation_claim_is_noop_and_old_endpoint_can_never_be_deleted(self):
        result=worker.cleanup_only(self.store,self.cfg,self.api,ENV,state_path=self.path)
        self.assertTrue(result['noCreationClaim']);self.assertEqual(self.api.calls,[])
        state={'batch':prep.BATCH,'jobId':prep.JOB_ID,'scope':prep.SCOPE,'name':worker.ENDPOINT_NAME,
            'image':self.cfg['image'],'githubRunId':ENV['GITHUB_RUN_ID'],'endpointId':worker.PREVIOUS_ENDPOINT}
        with self.assertRaisesRegex(worker.Refused,'CLEANUP_IDENTITY_INVALID'):
            worker.cleanup(self.api,state,self.cfg)
        self.assertEqual(self.api.calls,[])


if __name__=='__main__':unittest.main(verbosity=2)
