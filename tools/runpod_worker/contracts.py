"""Strict server/worker envelope. LLM text is data, never executable commands."""
from __future__ import annotations
import copy, hashlib, json, math, re, time
REVISION = 'astra-runpod-blender-v1'
QUALITY_REVISION = 'astra-runpod-blender-v3'
H100_PRINT_REVISION = 'astra-runpod-blender-h100-print-v1'
GENERIC_REVISION = 'worldifact-general-3d-pbr-v1'
H100_RETIRED_JOB_IDS = frozenset(('3b3b9cc5-8f43-4e48-bf56-ce2d3e2390c1',
                                'af2fc596-68c7-44a7-a8a8-7e8d4fd2b7e8'))
PRINT_PROFILE_FIELDS = ('process','material','units','heightMm','nozzleMm','lineWidthMm','layerHeightMm',
                       'minWallMm','minFeatureMm','clearanceMm','supportPolicy','supplierAccepted')
UUID = re.compile(r'[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}')
SHA = re.compile(r'[a-f0-9]{64}')

class Rejected(ValueError):
    pass

def exact(v, fields):
    return type(v) is dict and set(v) == set(fields)

def integer(v, low, high):
    return type(v) is int and low <= v <= high

def text(v, limit):
    return type(v) is str and 0 < len(v.strip()) <= limit and not any(ord(c) < 9 for c in v)

def validate_print_profile(profile):
    """Conservative operator screening requirements, not supplier certification."""
    ranges={'heightMm':(20,1000),'nozzleMm':(.2,1.2),'lineWidthMm':(.2,1.6),
            'layerHeightMm':(.05,.6),'minWallMm':(.4,10),'minFeatureMm':(.4,10),
            'clearanceMm':(.1,3)}
    if (not exact(profile,PRINT_PROFILE_FIELDS) or profile['units']!='mm'
            or profile['process']!='FDM' or profile['material']!='PLA'
            or profile['supportPolicy']!='REVIEW_REQUIRED' or profile['supplierAccepted'] is not False
            or not all(type(profile[k]) in (int,float) and math.isfinite(profile[k])
                       and lo<=profile[k]<=hi for k,(lo,hi) in ranges.items())):
        raise Rejected('INVALID_PRINT_PROFILE')
    if (profile['layerHeightMm']>.8*profile['nozzleMm']
            or not profile['nozzleMm']<=profile['lineWidthMm']<=1.5*profile['nozzleMm']
            or profile['minWallMm']<2*profile['lineWidthMm']
            or profile['minFeatureMm']<profile['lineWidthMm']):
        raise Rejected('PRINT_PROFILE_SCREENING_LIMITS')
    return copy.deepcopy(profile)

def validate_job(v, now_ms=None):
    now_ms = int(time.time()*1000) if now_ms is None else now_ms
    experimental=type(v) is dict and v.get('revision')==H100_PRINT_REVISION
    generic=type(v) is dict and v.get('revision')==GENERIC_REVISION
    fields=('revision','jobId','scope','reference','mask','planner','plan','settings','budget')
    if not exact(v,fields+(('printProfile',) if experimental else ())):
        raise Rejected('INVALID_JOB_FIELDS')
    if v['revision'] not in (REVISION,QUALITY_REVISION,H100_PRINT_REVISION,GENERIC_REVISION) or not isinstance(v['jobId'],str) or not UUID.fullmatch(v['jobId']) or not isinstance(v['scope'],str) or not SHA.fullmatch(v['scope']):
        raise Rejected('INVALID_JOB_IDENTITY')
    if experimental:
        if v['jobId'] in H100_RETIRED_JOB_IDS:raise Rejected('H100_FRESH_JOB_REQUIRED')
        validate_print_profile(v['printProfile'])
    prefix = f"jobs/{v['scope']}/{v['jobId']}/"
    for name in ('reference','mask'):
        item=v[name]
        if not exact(item, ('key','sha256')) or item['key'] != prefix+name+'.png' or not isinstance(item['sha256'],str) or not SHA.fullmatch(item['sha256']):
            raise Rejected('INVALID_SOURCE_OBJECT')
    evidence=v['planner']
    if not exact(evidence,('model','responseId','referenceSha256')) or evidence['referenceSha256']!=v['reference']['sha256']:
        raise Rejected('PLANNER_PROVENANCE_MISMATCH')
    if generic:
        # No invented paid Astra response ID; image-only TRELLIS conditioning
        # is never misrepresented as a text or multi-view generator.
        if evidence['model']!='no-astra-image-conditioned' or evidence['responseId']!='not-requested':
            raise Rejected('GENERIC_PLANNER_PROVENANCE_INVALID')
    elif evidence['model']!='gpt-6-astra' or not isinstance(evidence['responseId'],str) or not re.fullmatch(r'resp_[a-zA-Z0-9_-]{1,120}',evidence['responseId']):
        raise Rejected('PLANNER_PROVENANCE_MISMATCH')
    p=v['plan']
    if not exact(p, ('subject','description','preserve','unseenSurfaces','makeStatus')) or p['subject'] not in (('robot','person','prop','vehicle','building') if generic else ('robot','person','prop')) or not text(p['description'],1200) or type(p['preserve']) is not list or not 1 <= len(p['preserve']) <= 16 or not all(text(s,200) for s in p['preserve']) or not text(p['unseenSurfaces'],800) or p['makeStatus']!='NOT_VALIDATED':
        raise Rejected('INVALID_CHARACTER_PLAN')
    s=v['settings']
    quality=v['revision']==QUALITY_REVISION
    if not exact(s, ('seed','resolution','textureSize','targetFaces')) or not integer(s['seed'],0,2**31-1) or type(s['resolution']) is not int or s['resolution'] not in (512,1024,1536) or type(s['textureSize']) is not int or s['textureSize'] not in ((8192,) if experimental or generic else (2048,4096)) or not integer(s['targetFaces'],100000,1000000 if quality or experimental or generic else 500000):
        raise Rejected('INVALID_SETTINGS')
    # A separate bounded owner profile; no expansion of legacy customer jobs.
    if quality and (s['resolution'],s['textureSize'],s['targetFaces'])!=(1536,4096,1000000):
        raise Rejected('INVALID_QUALITY_PROFILE')
    if experimental and (s['resolution'],s['textureSize'],s['targetFaces'])!=(1536,8192,1000000):
        raise Rejected('INVALID_H100_PRINT_PROFILE')
    if generic and (s['resolution'],s['textureSize'],s['targetFaces'])!=(1536,8192,1000000):
        raise Rejected('INVALID_GENERIC_3D_PROFILE')
    b=v['budget']
    limits={'maxGpuMicroUsd':(1,20000000),'rateMicroUsdPerSecond':(1,100000),'executionSeconds':(5,900),
            'coldStartAllowanceSeconds':(0,600),'idleSeconds':(0,5),'expiresAt':(now_ms+1,now_ms+3600000)}
    if quality:
        limits.update(maxGpuMicroUsd=(1,2100000),executionSeconds=(5,1800),
                      rateMicroUsdPerSecond=(1,834))
    if experimental:
        limits.update(maxGpuMicroUsd=(1,4000000),executionSeconds=(5,1800),
                      rateMicroUsdPerSecond=(1,1667))
    if generic:
        limits.update(maxGpuMicroUsd=(1,6000000),executionSeconds=(5,1800),
                      rateMicroUsdPerSecond=(1,1667))
    if not exact(b, limits) or not all(integer(b[k],*r) for k,r in limits.items()):
        raise Rejected('INVALID_OR_EXPIRED_BUDGET')
    if b['expiresAt']-now_ms < b['executionSeconds']*1000+10000:raise Rejected('INSUFFICIENT_JOB_TTL')
    exposure=(b['executionSeconds']+b['coldStartAllowanceSeconds']+b['idleSeconds'])*b['rateMicroUsdPerSecond']
    if exposure>b['maxGpuMicroUsd']: raise Rejected('GPU_BUDGET_EXCEEDED')
    return copy.deepcopy(v)

def fingerprint(job):
    """Match server/runpodPipeline.ts fixed-order projection, including Unicode."""
    j=job;p=j['plan'];s=j['settings'];b=j['budget']
    values=[j['revision'],j['jobId'],j['scope'],j['reference']['key'],j['reference']['sha256'],j['mask']['key'],j['mask']['sha256'],
        j['planner']['model'],j['planner']['responseId'],j['planner']['referenceSha256'],
        p['subject'],p['description'],p['preserve'],p['unseenSurfaces'],p['makeStatus'],
        s['seed'],s['resolution'],s['textureSize'],s['targetFaces'],b['maxGpuMicroUsd'],b['rateMicroUsdPerSecond'],
        b['executionSeconds'],b['coldStartAllowanceSeconds'],b['idleSeconds'],b['expiresAt']]
    # Legacy fixed-order fingerprints stay byte-identical. The experimental
    # envelope binds physical dimensions and requirements to its one-shot claim.
    if j['revision']==H100_PRINT_REVISION:
        values.append([j['printProfile'][key] for key in PRINT_PROFILE_FIELDS])
    return hashlib.sha256(json.dumps(values,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
