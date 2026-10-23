"""One newly authorized Dragon revision; original Dragon and Earth stay immutable.

The existing native operator handles quote, one-shot claims and targeted cleanup.
This is real Shap-E text conditioning, not an 8K quality or MAKE claim.
"""
import base64, hashlib, json, math, os, re, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.general3d import native_text_h100_once as core
from native_text_shap_e import REVISION, validate

JOB = 'b7751195-6968-4fe1-b378-4f6a201dcd96'
SCOPE = '55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'
CONFIRM = 'ONE-NATIVE-DRAGON-V2-MAX-6USD'
EXPIRES = 1792843200  # 2026-10-24T12:00:00Z
PROMPT = ('One complete cinematic fantasy dragon, full body, four distinct legs, '
          'two expansive separated membranous wings with bony fingers, long curved '
          'muscular tail, horns, jaw, teeth and separate claws. Dark emerald and '
          'charcoal scales, amber eyes, pale scars and weathered wing skin. '
          'Standing pose, entire silhouette visible, no fused or extra limbs, '
          'no background, no text, no pedestal. A standalone three-dimensional creature.')

def reviewed_quote(api):
    """Price this new task separately from the user's existing idle endpoint.

    The owner explicitly requested additional paid GPU workers. Admit only the
    supplied existing endpoint with min=1/max=1, freshly observed without jobs;
    never disguise it as scale-to-zero or mutate it. All other always-on
    resources remain refused. Existing standing charges are not this job's bill.
    """
    from tools.runpod_owner_v3.execute import CONTROL, RUNTIME, rows
    endpoints = rows(api.request(CONTROL, 'GET', '/v2/serverless'), 'endpoints')
    pods = rows(api.request(CONTROL, 'GET', '/v2/pods'), 'pods')
    volumes = rows(api.request(CONTROL, 'GET', '/v2/network-volumes'), 'networkVolumes')
    core.require(not pods, 'PREEXISTING_PAID_POD_REQUIRES_REVIEW')
    for endpoint in endpoints:
        core.require(isinstance(endpoint, dict), 'ENDPOINT_METADATA_UNVERIFIED')
        limits = endpoint.get('workers', {})
        if limits.get('min') == 0:
            continue
        core.require(endpoint.get('id') == 's461jvmhr256g3' and endpoint.get('name') == 'WORLDIFACT-3D-FLEX'
                     and limits.get('min') == 1 and limits.get('max') == 1,
                     'UNREVIEWED_ALWAYS_ON_ENDPOINT')
        health = api.request(RUNTIME, 'GET', '/v2/s461jvmhr256g3/health')
        core.require(isinstance(health, dict) and health.get('jobs', {}).get('inQueue') == 0
                     and health.get('jobs', {}).get('inProgress') == 0, 'EXISTING_ENDPOINT_HAS_WORK')
    catalog = api.request(CONTROL, 'GET', '/v2/catalog/gpus?include=AVAILABILITY&product=SERVERLESS&count=1')
    core.require(isinstance(catalog, dict) and isinstance(catalog.get('gpus'), list) and len(catalog['gpus']) <= 300,
                 'H100_PRICE_CATALOG_UNVERIFIED')
    available = []
    for gpu in catalog['gpus']:
        if not isinstance(gpu, dict): continue
        rate = gpu.get('price', {}).get('serverless') if isinstance(gpu.get('price'), dict) else None
        if (gpu.get('pool') == core.POOL and gpu.get('memory') == 80 and re.search(r'\bH100\b', str(gpu.get('name','')), re.I)
            and type(rate) in (int,float) and math.isfinite(rate) and 0 < rate <= 5.25 and gpu.get('availability') in ('HIGH','MEDIUM','LOW')):
            available.append(rate)
    core.require(available, 'H100_80GB_COST_OR_SUPPLY_UNAVAILABLE')
    rate = min(available); micro = math.ceil(rate * 1000000 / 3600)
    modeled = (core.MAX_EXECUTION_SECONDS + core.MAX_COLD_SECONDS + core.IDLE_SECONDS) * micro
    core.require(modeled <= core.MAX_MODELED_MICRO_USD, 'MAXIMUM_H100_BUDGET_EXCEEDED')
    return {'hourlyUsd':rate, 'microUsdSecond':micro, 'modeledGpuUsd':modeled/1000000}, endpoints, len(volumes)

def dragon_job(identity, now):
    return validate({'revision': REVISION, 'jobId': identity['job'], 'scope': identity['scope'],
                     'subject': 'dragon', 'prompt': PROMPT, 'seed': 1042, 'expiresAt': now + 3600000}, now)

def bind(env, *, cleanup=False, now=None):
    core.require(env.get('NATIVE_TEXT_JOB_ID') == JOB and env.get('NATIVE_TEXT_SCOPE') == SCOPE,
                 'DRAGON_V2_FIXED_IDENTITY_REQUIRED')
    core.require(cleanup or (time.time() if now is None else now) < EXPIRES, 'DRAGON_V2_APPROVAL_EXPIRED')
    core.CONFIRM = CONFIRM
    core.PROMPT = PROMPT
    core.native_job = dragon_job
    core.quote = reviewed_quote
    # Preserve the original operator's real main/push/first-attempt/secret gates.
    return core.identity(env)

def seal_model(raw, report, public_pem):
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    core.require(len(raw) == report['bytes'] and hashlib.sha256(raw).hexdigest() == report['glbSha256'],
                 'DRAGON_V2_READBACK_MISMATCH')
    public = serialization.load_pem_public_key(public_pem)
    core.require(isinstance(public, rsa.RSAPublicKey) and public.key_size >= 3072, 'RECIPIENT_INVALID')
    key = os.urandom(32); nonce = os.urandom(12)
    aad = ('WORLDIFACT_DRAGON_V2_' + JOB).encode()
    payload = json.dumps({'report': report, 'glbBase64': base64.b64encode(raw).decode()}).encode()
    encrypted = AESGCM(key).encrypt(nonce, payload, aad)
    wrapped = public.encrypt(key, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    return {k: base64.b64encode(v).decode() for k,v in {'wrappedKey':wrapped, 'nonce':nonce, 'aad':aad, 'ciphertext':encrypted}.items()}

def collect(env):
    bind(env, cleanup=True)
    from storage import S3Store
    from tools.general3d.native_text_result_readback import verify_existing_result
    store = S3Store.from_env()
    from native_text_shap_e import PHASES, SAFE_FAILURES
    raw_failure = store.read(f'jobs/native-text-pilot-v1/{SCOPE}/{JOB}/failure.json', 262144)
    if raw_failure is not None:
        failure = json.loads(raw_failure)
        if isinstance(failure, dict):
            safe = {'jobId': JOB,
                    'lastDurablePhase': failure.get('lastDurablePhase') if failure.get('lastDurablePhase') in PHASES else 'UNKNOWN',
                    'reason': failure.get('reason') if failure.get('reason') in SAFE_FAILURES else 'NATIVE_TEXT_UNKNOWN_NO_PAID_RETRY',
                    'automaticRetry': False}
            Path('dragon-v2-diagnostics.json').write_text(json.dumps(safe)+'\n')
            print(json.dumps(safe))
    report = verify_existing_result(store, job_id=JOB, scope=SCOPE)
    raw = store.read(f'jobs/native-text-pilot-v1/{SCOPE}/{JOB}/outputs/game.glb', 64*1024*1024)
    core.require(raw is not None, 'DRAGON_V2_GLB_MISSING')
    sealed = seal_model(raw, report, (ROOT/'ops/DRAGON_V2_RECIPIENT.pem').read_bytes())
    Path('dragon-v2-model.sealed.json').write_text(json.dumps(sealed), encoding='utf8')
    Path('dragon-v2-readback.json').write_text(json.dumps(report)+'\n')
    print(json.dumps(report))

if __name__ == '__main__':
    try:
        action = sys.argv[1:] or ['--run']
        core.require(action in (['--run'], ['--cleanup'], ['--collect']), 'DRAGON_V2_ARGUMENTS_REFUSED')
        bind(os.environ, cleanup=action != ['--run'])
        if action == ['--cleanup']:
            if not core.cleanup_only(os.environ): raise SystemExit(2)
        elif action == ['--collect']:
            collect(os.environ)
        else:
            result = core.run(os.environ)
            if result['status'] != 'GAME_EXPERIMENTAL_REVIEW_REQUIRED' or result.get('durableReceiptCreated') is not True:
                raise SystemExit(2)
    except Exception as error:
        # SDK exceptions can contain private headers, object URLs or inputs.
        from tools.runpod_owner_v3.execute import safe_error
        print(json.dumps({'status':'DRAGON_V2_OPERATION_UNCONFIRMED','reason':safe_error(error)}))
        raise SystemExit(2) from None
