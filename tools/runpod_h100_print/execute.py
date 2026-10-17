"""One H100 request on a disposable endpoint with durable claims and cleanup.

This module never changes existing owner jobs or the idle shared endpoint.
Provider writes are one-shot; ambiguous paid submission requires reconciliation.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import time
import uuid

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from contracts import H100_PRINT_REVISION,validate_job,fingerprint,integer
from storage import S3Store,MAX_ARTIFACT,MAX_DECODER_ARTIFACT
from engine import h100_gpu_evidence
from tools.runpod_owner_v3.execute import (
    CONTROL,RUNTIME,PREVIOUS_ENDPOINT,REGISTRY,Provider,Refused,require,safe_error,
    valid_id,rows,inspect,readback as common_readback,local_json,read_final_result)
from tools.runpod_h100_print.prepare import (
    BATCH,SCOPE,JOB_ID,SETTINGS,MAX_GPU_MICRO_USD,IMAGE_NAMES,SHA,RUN_ID,
    config,checked_config,trusted_context,prefix,read_json,image_bytes,budget,
    job_from_plan,job_from_response,verify_image_proof,prompt_text,select_planner_response)

# Runpod's provider pool ID is distinct from the H100's Hopper/SM90 architecture.
# https://docs.runpod.io/flash/configuration/gpu-types
H100_POOL='ADA_80_PRO'
ENDPOINT_NAME='WORLDIFACT-H100-PRINT-V1'
WALL_SECONDS=2400
MODELED_SECONDS=2405
MAX_RATE=MAX_GPU_MICRO_USD//MODELED_SECONDS
BASE_ARTIFACT_NAMES={'raw/decoder.npz','raw/engine.json','raw/original.glb','raw/texture-evidence.json',
    'outputs/game.glb','outputs/source.blend','outputs/scene-report.json',
    'outputs/qa.initial.json','outputs/qa.json','outputs/print-qa.json'} | {
    'outputs/'+kind+'_'+view+'.png' for kind in ('pbr','clay')
    for view in ('front','three_quarter','side','back')}
MAKE_ARTIFACT_NAMES={'outputs/make.glb','outputs/make.stl','outputs/make.3mf','outputs/make.blend'}
STATE_PATH=Path('h100-print-local/state.json')


def gpu_price(api):
    catalog=api.request(CONTROL,'GET','/v2/catalog/gpus?include=AVAILABILITY&product=SERVERLESS&count=1')
    require(type(catalog) is dict and type(catalog.get('gpus')) is list
        and len(catalog['gpus'])<300,'GPU_CATALOG_UNVERIFIED')
    candidates=[]
    for gpu in catalog['gpus']:
        if type(gpu) is not dict:continue
        price=gpu.get('price',{}).get('serverless') if type(gpu.get('price')) is dict else None
        if (re.search(r'\bH100\b',str(gpu.get('name','')),re.I)
                and gpu.get('memory')==80 and gpu.get('pool')==H100_POOL
                and type(price) in (int,float) and math.isfinite(price) and 0<price<=6
                and gpu.get('availability') in ('HIGH','MEDIUM','LOW')):
            rate=math.ceil(price*1e6/3600)
            if rate<=MAX_RATE:
                candidates.append({'pool':H100_POOL,'name':gpu['name'],'memoryGb':80,
                    'pricePerHour':price,'rateMicroUsdPerSecond':rate,
                    'modeledExposureMicroUsd':rate*MODELED_SECONDS})
    require(candidates,'H100_80GB_POOL_PRICE_OR_AVAILABILITY_NOT_CONFIRMED')
    return min(candidates,key=lambda item:item['pricePerHour'])


def endpoint_plan(cfg,gpu,environment,run_id):
    storage={key:environment.get(key,'') for key in ('ARTIFACT_S3_ENDPOINT','ARTIFACT_BUCKET',
        'ARTIFACT_REGION','ARTIFACT_ACCESS_KEY_ID','ARTIFACT_SECRET_ACCESS_KEY')}
    require(re.fullmatch(r'https://[a-f0-9]{32}\.r2\.cloudflarestorage\.com/?',storage['ARTIFACT_S3_ENDPOINT'])
        and all(storage[key] for key in ('ARTIFACT_BUCKET','ARTIFACT_ACCESS_KEY_ID','ARTIFACT_SECRET_ACCESS_KEY')),
        'PRIVATE_STORAGE_CONFIGURATION_REQUIRED')
    return {'name':ENDPOINT_NAME,'image':cfg['image'],'registry':REGISTRY,'type':'QUEUE',
        'gpu':{'pools':[H100_POOL],'count':1,'minCudaVersion':'12.4'},'disk':100,
        'workers':{'min':0,'max':1,'idleTimeout':5},'scaling':{'type':'QUEUE_DELAY','queueDelay':4},
        'timeout':1800000,'flashboot':'OFF','dataCenterIds':[],'mounts':{'network':[],'global':[]},
        'env':{**storage,'ENABLE_RUNPOD_WORKER':'true','ENABLE_H100_PRINT_EXPERIMENT':'true',
            'WORLDIFACT_H100_PRINT_JOB_ID':JOB_ID,'WORLDIFACT_H100_PRINT_SCOPE':SCOPE,
            'WORLDIFACT_H100_PRINT_IMAGE':cfg['image'],'WORLDIFACT_H100_PRINT_BATCH':BATCH,
            'WORLDIFACT_H100_PRINT_RUN_ID':run_id}}


def readback(endpoint,planned):
    common_readback(endpoint,planned)
    environment=endpoint.get('env')
    required={key:value for key,value in planned['env'].items()
        if key.startswith('WORLDIFACT_H100_') or key in ('ENABLE_RUNPOD_WORKER','ENABLE_H100_PRINT_EXPERIMENT')}
    require(type(environment) is dict and all(environment.get(key)==value for key,value in required.items())
        and endpoint['gpu'].get('minCudaVersion')=='12.4','H100_ENDPOINT_CONTEXT_READBACK_MISMATCH')


def identity(endpoint,cfg,run_id):
    require(type(endpoint) is dict and valid_id(endpoint.get('id'))
        and endpoint['id']!=PREVIOUS_ENDPOINT,'UNSAFE_ENDPOINT_ID')
    return {'batch':BATCH,'jobId':JOB_ID,'scope':SCOPE,'endpointId':endpoint['id'],
        'name':ENDPOINT_NAME,'image':cfg['image'],'githubRunId':run_id}


def check_identity(state,cfg):
    require(type(state) is dict and state.get('batch')==BATCH and state.get('jobId')==JOB_ID
        and state.get('scope')==SCOPE and state.get('name')==ENDPOINT_NAME
        and state.get('image')==cfg['image'] and valid_id(state.get('endpointId'))
        and state['endpointId']!=PREVIOUS_ENDPOINT and type(state.get('githubRunId')) is str
        and RUN_ID.fullmatch(state['githubRunId']) is not None,'CLEANUP_IDENTITY_INVALID')


def matches_owner(endpoint,cfg,run_id):
    environment=endpoint.get('env',{}) if type(endpoint) is dict else {}
    return (type(endpoint) is dict and endpoint.get('name')==ENDPOINT_NAME
        and endpoint.get('image')==cfg['image'] and endpoint.get('registry')==REGISTRY
        and type(environment) is dict and environment.get('WORLDIFACT_H100_PRINT_JOB_ID')==JOB_ID
        and environment.get('WORLDIFACT_H100_PRINT_SCOPE')==SCOPE
        and environment.get('WORLDIFACT_H100_PRINT_RUN_ID')==run_id
        and environment.get('WORLDIFACT_H100_PRINT_IMAGE')==cfg['image'])


def reconcile_create(api,cfg,run_id):
    endpoints=rows(api.request(CONTROL,'GET','/v2/serverless'),'endpoints')
    matches=[ep for ep in endpoints if type(ep) is dict and ep.get('name')==ENDPOINT_NAME]
    require(len(matches)<=1,'AMBIGUOUS_H100_ENDPOINT_IDENTITY')
    if not matches:return None
    require(matches_owner(matches[0],cfg,run_id),'AMBIGUOUS_H100_ENDPOINT_OWNERSHIP')
    return identity(matches[0],cfg,run_id)


def cleanup(api,state,cfg,clock=time.monotonic,sleep=time.sleep):
    check_identity(state,cfg)
    path='/v2/serverless/'+state['endpointId'];current=api.request(CONTROL,'GET',path)
    if current is None:return {'deleted':True,'alreadyAbsent':True,'endpointId':state['endpointId']}
    require(current.get('id')==state['endpointId'] and matches_owner(current,cfg,state['githubRunId']),
        'CLEANUP_PROVIDER_IDENTITY_MISMATCH')
    delete_error=None
    try:api.request(CONTROL,'DELETE',path)
    except Exception as error:delete_error=safe_error(error)
    # No second DELETE here, even if its response was lost. Reconcile only by GET.
    end=clock()+120
    for _ in range(12):
        if clock()>=end:break
        try:
            if api.request(CONTROL,'GET',path) is None:
                return {'deleted':True,'endpointId':state['endpointId'],
                    'deleteResponseAmbiguous':delete_error is not None}
        except Exception:pass
        sleep(min(5,max(0,end-clock())))
    return {'deleted':False,'endpointId':state['endpointId'],
        'reason':delete_error or 'ENDPOINT_DELETION_NOT_CONFIRMED'}


def save_cleanup(store,state,result,run_id):
    proof={'batch':BATCH,'jobId':JOB_ID,'scope':SCOPE,'identity':state,'cleanup':result}
    key=prefix()+'operator-cleanup/'+run_id+'-'+uuid.uuid4().hex+'.json'
    require(store.create_json(key,proof),'CLEANUP_PROOF_CONFLICT')
    if result.get('deleted'):
        canonical=prefix()+'operator-cleanup.json'
        if not store.create_json(canonical,proof):
            previous=read_json(store,canonical)
            require(type(previous) is dict and previous.get('cleanup',{}).get('deleted') is True
                and previous.get('identity',{}).get('endpointId')==state['endpointId'],'CLEANUP_PROOF_CONFLICT')
    return key


def verified_json(store,artifact):
    raw=store.read(artifact['key'],262144)
    require(raw is not None and len(raw)==artifact['bytes']
        and hashlib.sha256(raw).hexdigest()==artifact['sha256'],'DURABLE_QA_BYTES_MISMATCH')
    value=json.loads(raw);require(type(value) is dict,'DURABLE_QA_OBJECT_REQUIRED')
    return value


def verify_result(store,cfg,job,output):
    p=prefix();fp=fingerprint(job)
    require(type(output) is dict and output.get('state')=='REVIEW_REQUIRED'
        and output.get('revision')==H100_PRINT_REVISION and output.get('jobId')==JOB_ID
        and output.get('fingerprint')==fp and output.get('inferenceAttempts')==1
        and output.get('geometryEngine')=='microsoft/TRELLIS.2-4B'
        and output.get('referenceSha256')==job['reference']['sha256']
        and output.get('planner')==job['planner'] and output.get('printProfile')==cfg['printProfile']
        and output.get('experiment')=='H100_PRINT_V1'
        and all(output.get(key) is False for key in
            ('printReady','visualAccepted','supplierAccepted','slicerVerified','physicalPrintVerified')),
        'GENERATION_FAILED_RECONCILE_SAVED_CHECKPOINTS')
    exported=output.get('makeArtifactsExported');make_status=output.get('makeStatus')
    require(type(exported) is bool and make_status in ('REFUSED','REVIEW_REQUIRED')
        and (not exported or make_status=='REVIEW_REQUIRED'),'INVALID_MAKE_EXPORT_REPORT')
    expected=BASE_ARTIFACT_NAMES | (MAKE_ARTIFACT_NAMES if exported else set())
    artifacts=output.get('artifacts')
    require(type(artifacts) is list and len(artifacts)==len(expected)
        and all(type(item) is dict for item in artifacts)
        and {item.get('key') for item in artifacts}=={p+name for name in expected},
        'DURABLE_ARTIFACT_SET_INCOMPLETE')
    for item in artifacts:
        limit=MAX_DECODER_ARTIFACT if item['key']==p+'raw/decoder.npz' else MAX_ARTIFACT
        require(integer(item.get('bytes'),1,limit) and type(item.get('sha256')) is str
            and SHA.fullmatch(item['sha256']) is not None and type(item.get('mime')) is str,
            'INVALID_DURABLE_ARTIFACT_RECEIPT')
    by_key={item['key']:item for item in artifacts}
    gpu=output.get('gpuEvidence');texture=output.get('textureEvidence');game_texture=output.get('gameTextureEvidence')
    require(type(gpu) is dict and gpu.get('source')=='CUDA_RUNTIME_QUERY'
        and gpu.get('computeCapability')==[9,0] and gpu.get('configuredImage')==cfg['image']
        and type(gpu.get('kernelPreflight')) is dict and gpu['kernelPreflight'].get('status')=='PASS',
        'H100_RUNTIME_PROVENANCE_MISSING')
    h100_gpu_evidence(gpu.get('name'),gpu.get('vramBytes'),9,0,gpu.get('torch'),gpu.get('cudaBuild'))
    require(type(texture) is dict and texture.get('status')=='VERIFIED_EXPORTED_TEXTURE_DIMENSIONS'
        and texture.get('expectedWidth')==8192 and texture.get('expectedHeight')==8192
        and texture.get('sourceSha256')==job['reference']['sha256']
        and texture.get('glbSha256')==by_key[p+'raw/original.glb']['sha256']
        and texture.get('detailOrigin')=='NATIVE_DECODER_PBR_VOLUME_BAKED_TO_UV_ATLAS'
        and texture.get('atlasResizedAfterBake') is False and texture.get('geometry8KClaimed') is False
        and texture.get('observed8KDetailClaimed') is False
        and type(texture.get('images')) is list and 1<=len(texture['images'])<=16
        and all(type(image) is dict and image.get('width')==8192 and image.get('height')==8192
            and image.get('decoded') is True for image in texture['images']),
        'EXPORTED_8192_TEXTURE_EVIDENCE_MISSING')
    require(type(game_texture) is dict and game_texture.get('status')=='VERIFIED_EXPORTED_TEXTURE_DIMENSIONS'
        and game_texture.get('expectedWidth')==8192 and game_texture.get('expectedHeight')==8192
        and game_texture.get('glbSha256')==by_key[p+'outputs/game.glb']['sha256']
        and game_texture.get('observed8KDetailClaimed') is False
        and type(game_texture.get('images')) is list and 1<=len(game_texture['images'])<=16
        and all(type(image) is dict and image.get('width')==8192 and image.get('height')==8192
            and image.get('decoded') is True for image in game_texture['images']),
        'GAME_8192_TEXTURE_EVIDENCE_MISSING')
    engine=verified_json(store,by_key[p+'raw/engine.json'])
    texture_file=verified_json(store,by_key[p+'raw/texture-evidence.json'])
    print_qa=verified_json(store,by_key[p+'outputs/print-qa.json'])
    require(engine.get('gpu')==gpu and engine.get('sourceSha256')==job['reference']['sha256']
        and engine.get('textureEvidence',{}).get('status')=='PENDING_EXPORT'
        and texture_file==texture,'DURABLE_NATIVE_PROVENANCE_MISMATCH')
    require(print_qa.get('status')==make_status and print_qa.get('makeArtifactsExported') is exported
        and all(print_qa.get(key) is False for key in ('printReady','visualAccepted','supplierAccepted')),
        'DURABLE_PRINT_QA_MISMATCH')
    # All large artifacts are hashed/downloaded by the separate post-cleanup
    # collector. This receipt does not pretend the manifest alone verifies them.
    return {'artifactCount':len(artifacts),'inferenceAttempts':1,'makeStatus':make_status,
        'makeArtifactsExported':exported,'gpuEvidence':gpu,'textureEvidence':texture,
        'gameTextureEvidence':game_texture,
        'largeArtifactBytesVerified':False,'postCleanupCollectionRequired':True}


def execute(store,cfg,api,environment,*,clock=time.monotonic,wall=time.time,sleep=time.sleep,state_path=STATE_PATH,
        gpu_resume_prior_run=None,root=ROOT):
    run_id=trusted_context(environment);checked_config(cfg,wall());p=prefix()
    require(type(cfg.get('imageReceiptSha256')) is str and SHA.fullmatch(cfg['imageReceiptSha256']) is not None,
        'VERIFIED_H100_IMAGE_RECEIPT_REQUIRED')
    prepared=read_json(store,p+'prepared-job.json')
    require(type(prepared) is dict,'PREPARED_JOB_REQUIRED')
    gpu_resume=None
    if gpu_resume_prior_run is not None:
        from tools.runpod_h100_print import resume_gpu
        gpu_resume=resume_gpu.authorize_gpu_resume(store,cfg,environment,gpu_resume_prior_run,root=root,wall=wall)
        require(gpu_resume['gpuPool']==H100_POOL,'GPU_RESUME_POOL_CHANGED')
        selection=select_planner_response(store,cfg,root=root)
    else:selection=select_planner_response(store,cfg)
    expected=job_from_response(cfg,selection['response'],int(wall()*1000))
    require({k:v for k,v in prepared.items() if k!='budget'}=={k:v for k,v in expected.items() if k!='budget'},
        'PREPARED_JOB_SOURCE_OR_PROFILE_CHANGED')
    astra_claim=selection['claim'];planner_resume=selection['plannerResume']
    if planner_resume is not None:
        require(astra_claim.get('githubRunId')==(gpu_resume['priorExecutionRunId'] if gpu_resume else run_id),
            'ASTRA_REPAIR_WORKFLOW_RUN_CHANGED')
        review=read_json(store,p+'astra-review-receipt.json')
        require(type(review) is dict and review.get('responseId')==selection['response']['id']
            and review.get('plannerResume')==planner_resume,'ASTRA_REPAIR_REVIEW_RECEIPT_CHANGED')
    from tools.runpod_h100_print.resume_gpu import require_unclaimed_gpu
    require_unclaimed_gpu(store)
    for name in IMAGE_NAMES:image_bytes(store,cfg,name)
    account=inspect(api);gpu=gpu_price(api)
    job=copy.deepcopy(prepared);job['budget']=budget(int(wall()*1000),gpu['rateMicroUsdPerSecond'])
    job=validate_job(job,int(wall()*1000));fp=fingerprint(job)
    planned=endpoint_plan(cfg,gpu,environment,run_id)
    require(store.create_json(p+'operator-run-claim.json',{'batch':BATCH,'jobId':JOB_ID,'scope':SCOPE,
        'image':cfg['image'],'imageReceiptSha256':cfg['imageReceiptSha256'],'sourceManifestSha256':cfg['sourceManifestSha256'],
        'reviewManifestSha256':cfg['reviewManifestSha256'],'printProfile':copy.deepcopy(job['printProfile']),
        'name':ENDPOINT_NAME,'githubRunId':run_id,'fingerprint':fp,
        **({'plannerResume':planner_resume} if planner_resume is not None else {}),
        **({'gpuResume':gpu_resume} if gpu_resume is not None else {})}),'H100_RUN_ALREADY_CLAIMED')
    path=Path(state_path)
    proof={'batch':BATCH,'jobId':JOB_ID,'scope':SCOPE,'githubRunId':run_id,'image':cfg['image'],
        'sourceManifestSha256':cfg['sourceManifestSha256'],'reviewManifestSha256':cfg['reviewManifestSha256'],
        'printProfile':copy.deepcopy(job['printProfile']),
        'status':'FAILED_RECONCILE','accountBefore':account,'gpu':gpu,'settings':job['settings'],
        'gpuReservedMicroUsd':MAX_GPU_MICRO_USD,'providerInvoiceCapAbsolute':False,
        'astraPromptSha256':astra_claim['promptSha256'],
        'customerRoutingChanged':False,'automaticRetryAllowed':False,'startedAtUnixMs':int(wall()*1000)}
    if planner_resume is not None:proof['plannerResume']=planner_resume
    if gpu_resume is not None:proof['gpuResume']=gpu_resume
    state=None;create_started=False;end=clock()+WALL_SECONDS;phase='ENDPOINT_SETUP'
    try:
        create_started=True
        created=api.request(CONTROL,'POST','/v2/serverless',planned)
        state=identity(created,cfg,run_id);local_json(path,state)
        require(store.create_json(p+'operator-endpoint.json',state),'ENDPOINT_IDENTITY_COMMIT_CONFLICT')
        readback(created,planned)
        actual=api.request(CONTROL,'GET','/v2/serverless/'+state['endpointId']);readback(actual,planned)
        require(end-clock()>1800,'INSUFFICIENT_REMAINING_EXECUTION_TIME')
        phase='DISPATCH'
        require(store.create_json(p+'operator-dispatch-claim.json',{'batch':BATCH,'jobId':JOB_ID,
            'sourceManifestSha256':cfg['sourceManifestSha256'],'reviewManifestSha256':cfg['reviewManifestSha256'],
            'fingerprint':fp,'job':job,'endpointId':state['endpointId']}),'DISPATCH_ALREADY_CLAIMED_NO_RETRY')
        accepted=api.request(RUNTIME,'POST','/v2/'+state['endpointId']+'/run',
            {'input':job,'policy':{'executionTimeout':1800000,'ttl':2400000}})
        require(type(accepted) is dict and valid_id(accepted.get('id')),'SUBMISSION_UNKNOWN_NO_RETRY')
        state['providerId']=accepted['id'];local_json(path,state)
        require(store.create_json(p+'operator-provider-job.json',{'jobId':JOB_ID,'endpointId':state['endpointId'],
            'providerId':accepted['id'],'fingerprint':fp}),'PROVIDER_JOB_ID_COMMIT_CONFLICT')
        proof.update(endpointId=state['endpointId'],providerId=accepted['id'],fingerprint=fp)
        phase='POLL';terminal=None
        while clock()<end:
            status=api.request(RUNTIME,'GET','/v2/'+state['endpointId']+'/status/'+accepted['id'])
            require(type(status) is dict and status.get('status') in
                ('IN_QUEUE','IN_PROGRESS','COMPLETED','FAILED','CANCELLED','TIMED_OUT'),'JOB_STATUS_UNKNOWN')
            if status['status'] in ('COMPLETED','FAILED','CANCELLED','TIMED_OUT'):
                terminal=status;break
            sleep(min(15,max(0,end-clock())))
        require(terminal is not None,'H100_WALL_CLOCK_LIMIT')
        phase='PROVIDER_RESULT';proof['providerStatus']=terminal['status']
        for field in ('executionTime','delayTime'):
            if type(terminal.get(field)) in (int,float) and math.isfinite(terminal[field]) and terminal[field]>=0:
                proof[field+'Ms']=terminal[field]
        require(terminal['status']=='COMPLETED','GENERATION_FAILED_RECONCILE_SAVED_CHECKPOINTS')
        output=terminal.get('output');phase='DURABLE_RESULT'
        durable=read_final_result(store,p+'result.json',sleep)
        require(durable==output,'DURABLE_RESULT_MISMATCH')
        phase='ARTIFACT_AND_GPU_EVIDENCE'
        proof.update(verify_result(store,cfg,job,durable),status='EXPORTED_REVIEW_REQUIRED')
    except Exception as error:
        proof['failure']=safe_error(error);proof['failurePhase']=phase
        name=type(error).__name__;proof['failureType']=name if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,79}',name) else 'Exception'
    finally:
        if state is None and create_started:
            try:
                state=reconcile_create(api,cfg,run_id)
                if state:
                    local_json(path,state)
                    try:store.create_json(p+'operator-endpoint.json',state)
                    except Exception:proof['endpointIdentityStorageConfirmed']=False
                else:proof['unconfirmedCreateRequiresReconciliation']=True
            except Exception as error:proof['createReconciliationFailure']=safe_error(error)
        if state:
            try:proof['cleanup']=cleanup(api,state,cfg,clock,sleep)
            except Exception as error:proof['cleanup']={'deleted':False,'reason':safe_error(error),'endpointId':state['endpointId']}
            try:proof['cleanupProofKey']=save_cleanup(store,state,proof['cleanup'],run_id)
            except Exception:proof['cleanupProofStorageConfirmed']=False
        else:proof['cleanup']={'deleted':False,'reason':'NO_CONFIRMED_CREATED_IDENTITY'}
        if proof['cleanup'].get('deleted') is not True:proof['status']='FAILED_RECONCILE'
        proof['finishedAtUnixMs']=int(wall()*1000)
        try:proof['executionReceiptStored']=bool(store.create_json(p+'operator-execution.json',proof))
        except Exception:proof['executionReceiptStored']=False
        if not proof['executionReceiptStored']:proof['status']='FAILED_RECONCILE'
        local_json(path.with_name('execution-receipt.json'),proof)
    return proof


def cleanup_only(store,cfg,api,environment,*,state_path=STATE_PATH,clock=time.monotonic,sleep=time.sleep):
    run_id=trusted_context(environment,cleanup=True);checked_config(cfg,allow_expired=True)
    path=Path(state_path);local=json.loads(path.read_text()) if path.is_file() and not path.is_symlink() else None
    storage_unavailable=False
    try:durable=read_json(store,prefix()+'operator-endpoint.json')
    except Exception:durable=None;storage_unavailable=True
    state=local or durable
    if local and durable:
        require(all(local.get(key)==durable.get(key) for key in
            ('batch','jobId','scope','endpointId','name','image','githubRunId')),'CLEANUP_LOCAL_DURABLE_IDENTITY_MISMATCH')
    if state is None:
        try:claim=read_json(store,prefix()+'operator-run-claim.json')
        except Exception:claim=None;storage_unavailable=True
        if claim is None and not storage_unavailable:
            result={'deleted':True,'noOwnedEndpoint':True,'noCreationClaim':True,
                'status':'NOTHING_CREATED_NO_PROVIDER_MUTATION'}
            local_json(path.with_name('cleanup-receipt.json'),result);return result
        if claim is not None:
            require(type(claim) is dict and claim.get('image')==cfg['image'] and claim.get('jobId')==JOB_ID
                and claim.get('name')==ENDPOINT_NAME and claim.get('githubRunId')==run_id,
                'CLEANUP_RUN_CLAIM_REQUIRED')
        # During an object-store outage the exact provider job/scope/image/run
        # markers can still prove ownership. Never match on a friendly name alone.
        state=reconcile_create(api,cfg,run_id)
        if state is None and storage_unavailable:
            result={'deleted':True,'noOwnedEndpoint':True,'storageUnavailable':True,
                'status':'NO_MATCHING_CREATED_ENDPOINT_IN_COMPLETE_INVENTORY'}
            local_json(path.with_name('cleanup-receipt.json'),result);return result
        require(state is not None,'CREATE_IDENTITY_STILL_UNKNOWN')
    require(state.get('githubRunId')==run_id,'CLEANUP_DIFFERENT_WORKFLOW_RUN')
    result=cleanup(api,state,cfg,clock,sleep)
    try:result['proofKey']=save_cleanup(store,state,result,run_id)
    except Exception:result['proofStorageConfirmed']=False
    local_json(path.with_name('cleanup-receipt.json'),result)
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--cleanup',action='store_true')
    parser.add_argument('--gpu-resume-prior-run',type=Path);args=parser.parse_args()
    try:
        trusted_context(os.environ,cleanup=args.cleanup)
        cfg=config(allow_expired=args.cleanup)
        if not args.cleanup:cfg['imageReceiptSha256']=verify_image_proof(cfg)
        prior=None
        if args.gpu_resume_prior_run is not None:
            require(not args.cleanup,'GPU_RESUME_CLEANUP_ARGUMENT_CONFLICT')
            from tools.runpod_h100_print.resume_gpu import read_prior_run
            prior=read_prior_run(args.gpu_resume_prior_run)
        api=Provider(os.environ.get('RUNPOD_API_KEY'));store=S3Store.from_env()
        result=cleanup_only(store,cfg,api,os.environ) if args.cleanup else execute(store,cfg,api,os.environ,
            gpu_resume_prior_run=prior)
        print(json.dumps(result))
        return 0 if (result.get('deleted') is True if args.cleanup else result.get('status')=='EXPORTED_REVIEW_REQUIRED') else 2
    except Exception as error:
        print(json.dumps({'status':'REFUSED','reason':safe_error(error)}));return 2


if __name__=='__main__':sys.exit(main())
