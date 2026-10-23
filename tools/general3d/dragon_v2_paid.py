"""One newly authorized Dragon revision; original Dragon and Earth stay immutable.

The existing native operator handles quote, one-shot claims and targeted cleanup.
This is real Shap-E text conditioning, not an 8K quality or MAKE claim.
"""
import base64, hashlib, json, os, sys, time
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
    except Exception:
        # SDK exceptions can contain private headers, object URLs or inputs.
        print('DRAGON_V2_OPERATION_UNCONFIRMED_SEE_PRIVATE_RECEIPT')
        raise SystemExit(2) from None
