"""Prepare ONE owner-authorized image-conditioned generic3D job in private R2.

Run only from a trusted operator with ARTIFACT_* credentials. The source and
binary mask are required real files, never a public URL or shell command.
No GPU, Astra call, browser upload or customer charge is performed here.
"""
from __future__ import annotations
import argparse,hashlib,json,re,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from storage import S3Store
from contracts import GENERIC_REVISION,validate_job,fingerprint

UUID=re.compile(r'[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}')
SHA=re.compile(r'[a-f0-9]{64}')
ALLOWED=('person','robot','prop','vehicle','building')

def check_image(path:Path,mask=False,expected_dimensions=None):
    from PIL import Image
    if not path.is_file() or path.is_symlink() or not 100<=path.stat().st_size<=12*1024*1024:
        raise ValueError('SOURCE_IMAGE_NOT_LOCAL_PNG')
    with Image.open(path) as img:
        if img.format!='PNG' or min(img.size)<32 or img.width*img.height>16_000_000:
            raise ValueError('IMAGE_DIMENSIONS_OR_FORMAT_INVALID')
        img.load()
        if expected_dimensions and img.size!=expected_dimensions:
            raise ValueError('SOURCE_AND_MASK_DIMENSIONS_DIFFER')
        if mask:
            hist=img.convert('L').histogram()
            fraction=sum(hist[205:])/(img.width*img.height)
            if not .01<fraction<.98:raise ValueError('BINARY_FOREGROUND_MASK_REQUIRED')
        return img.size

def prepare(store,scope,job_id,reference,mask,subject,description,*,timestamp_ms=None):
    if not SHA.fullmatch(scope) or not UUID.fullmatch(job_id):
        raise ValueError('OWNER_JOB_IDENTITY_INVALID')
    if subject not in ALLOWED or not isinstance(description,str) or not 5<=len(description)<=1000:
        raise ValueError('GENERIC_SUBJECT_OR_DESCRIPTION_INVALID')
    dims=check_image(reference)
    check_image(mask,True,dims)
    prefix=f'jobs/{scope}/{job_id}/'
    for name in ('reference.png','mask.png','prepared-general3d.json',
                 'claim.json','result.json','operator-run-claim.json'):
        if store.read(prefix+name,262144) is not None:
            raise ValueError('JOB_ALREADY_STAGED_RECONCILE_ONLY')
    metadata={}
    for kind,file in (('reference',reference),('mask',mask)):
        key=prefix+kind+'.png'
        receipt=store.put_file(key,file,'image/png')
        metadata[kind]={'key':key,'sha256':receipt['sha256']}
    now=int(time.time()*1000) if timestamp_ms is None else timestamp_ms
    job={'revision':GENERIC_REVISION,'jobId':job_id,'scope':scope,
         'reference':metadata['reference'],'mask':metadata['mask'],
         'planner':{'model':'no-astra-image-conditioned','responseId':'not-requested',
                    'referenceSha256':metadata['reference']['sha256']},
         'plan':{'subject':subject,'description':description,
                 'preserve':['original reference silhouette','separate PBR UV surfaces'],
                 'unseenSurfaces':'INFERRED_FROM_SINGLE_VIEW_NOT_GENUINE_MULTIVIEW',
                 'makeStatus':'NOT_VALIDATED'},
         'settings':{'seed':42,'resolution':1536,'textureSize':8192,'targetFaces':1000000},
         'budget':{'maxGpuMicroUsd':6000000,'rateMicroUsdPerSecond':1000,
                   'executionSeconds':1800,'coldStartAllowanceSeconds':600,
                   'idleSeconds':5,'expiresAt':now+3600000}}
    prepared=validate_job(job,now)
    if not store.create_json(prefix+'prepared-general3d.json',prepared):
        raise ValueError('PREPARED_RECEIPT_ALREADY_EXISTS_NO_RETRY')
    return {'stage':'PRIVATE_PREPARED_SOURCE_DURABLE','jobId':job_id,
            'scope':scope,'fingerprint':fingerprint(prepared),
            'referenceSha256':prepared['reference']['sha256'],
            'maskSha256':prepared['mask']['sha256'],
            'references':1,'trueMultiviewConditioning':False,
            'gpuStarted':False,'paidCalls':0}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--scope',required=True)
    parser.add_argument('--job-id',required=True)
    parser.add_argument('--reference',type=Path,required=True)
    parser.add_argument('--mask',type=Path,required=True)
    parser.add_argument('--subject',choices=ALLOWED,required=True)
    parser.add_argument('--description',required=True)
    args=parser.parse_args()
    try:
        receipt=prepare(S3Store.from_env(),args.scope,args.job_id,
            args.reference,args.mask,args.subject,args.description)
        print(json.dumps(receipt))
    except Exception:
        print(json.dumps({'status':'PRIVATE_JOB_NOT_PREPARED_REQUIRES_REVIEW',
                          'newPaidCalls':0,'automaticRetry':False}))
        raise SystemExit(2)

if __name__=='__main__':main()
