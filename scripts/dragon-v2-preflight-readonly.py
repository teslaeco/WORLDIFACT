"""GET-only diagnosis of the fixed Dragon V2 attempt; no provider/storage writes."""
import json, os, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.general3d import native_text_h100_once as core
from tools.runpod_owner_v3.execute import Provider, safe_error, CONTROL, RUNTIME, rows
from storage import S3Store
JOB = 'b7751195-6968-4fe1-b378-4f6a201dcd96'
SCOPE = '55055d5f79ce5573d5fb08fb0b0ca7295fe32385ba172872dc2843b51d5d7249'
class ReadOnly:
    def __init__(self, inner): self.inner = inner
    def request(self, origin, method, path, body=None):
        if method != 'GET' or body is not None: raise ValueError('DIAGNOSTIC_READ_ONLY')
        return self.inner.request(origin, method, path)
def diagnose(api, store):
    report = {'jobId': JOB, 'providerWrites': 0, 'storageWrites': 0}
    for name, path, key in [('endpoints','/v2/serverless','endpoints'), ('pods','/v2/pods','pods'), ('volumes','/v2/network-volumes','networkVolumes')]:
        try:
            values = rows(api.request(CONTROL, 'GET', path), key)
            report[name] = {'count': len(values)}
            if name == 'endpoints':
                report[name]['workerLimits'] = [{'min': v.get('workers', {}).get('min'), 'max': v.get('workers', {}).get('max')} for v in values]
        except Exception as error: report[name] = {'reason': safe_error(error)}
    try: report['quote'] = core.quote(api)[0]
    except Exception as error: report['quote'] = {'reason': safe_error(error)}
    report['objects'] = {}
    accepted = None
    for filename in ('operator-create-intent.json','operator-dispatch-claim.json','operator-provider-accepted.json','claim.json','result.json','failure.json'):
        try:
            raw = store.read(f'jobs/native-text-pilot-v1/{SCOPE}/{JOB}/{filename}', 262144)
            report['objects'][filename] = {'present': raw is not None}
            if filename == 'operator-provider-accepted.json' and raw is not None: accepted = json.loads(raw)
        except Exception as error: report['objects'][filename] = {'reason': safe_error(error)}
    if isinstance(accepted, dict) and all(isinstance(accepted.get(k), str) and re.fullmatch(r'[A-Za-z0-9_-]{5,100}', accepted[k]) for k in ('endpointId','providerId')):
        endpoint, provider = accepted['endpointId'], accepted['providerId']
        report['provider'] = {'endpointId':endpoint, 'jobId':provider}
        try:
            detail = api.request(CONTROL, 'GET', '/v2/serverless/'+endpoint)
            if isinstance(detail, dict):
                report['endpointConfiguration'] = {k:detail.get(k) for k in ('id','name','image','registry','type','disk','timeout','workers','gpu')}
                environment = detail.get('env')
                report['endpointConfiguration']['environmentReturned'] = isinstance(environment,dict) and bool(environment)
                report['endpointConfiguration']['jobBindingMatches'] = isinstance(environment,dict) and environment.get('WORLDIFACT_NATIVE_TEXT_JOB_ID')==JOB
                report['endpointConfiguration']['scopeBindingMatches'] = isinstance(environment,dict) and environment.get('WORLDIFACT_NATIVE_TEXT_SCOPE')==SCOPE
        except Exception: report['endpointConfigurationReadIncomplete'] = True
        try:
            value = api.request(RUNTIME, 'GET', f'/v2/{endpoint}/status/{provider}')
            status = value.get('status') if isinstance(value, dict) else None
            report['provider']['status'] = status if status in ('IN_QUEUE','IN_PROGRESS','COMPLETED','FAILED','CANCELLED','CANCELED','TIMED_OUT') else 'UNKNOWN'
            health = api.request(RUNTIME, 'GET', f'/v2/{endpoint}/health')
            report['provider']['workers'] = {k:v for k,v in health.get('workers',{}).items() if k in ('idle','initializing','running','unhealthy','throttled','ready') and type(v) is int and 0 <= v <= 10000}
        except Exception as error: report['provider']['reason'] = safe_error(error)
        from native_text_shap_e import PHASES
        report['lastDurableWorkerPhase'] = None
        for phase in PHASES:
            try:
                raw = store.read(f'jobs/native-text-pilot-v1/{SCOPE}/{JOB}/progress/{phase}.json',262144)
                if raw is not None:
                    value = json.loads(raw)
                    if value.get('phase') == phase and value.get('fingerprint') == accepted.get('fingerprint'):
                        report['lastDurableWorkerPhase'] = phase
            except Exception: report['workerProgressReadIncomplete'] = True
    return report
if __name__ == '__main__':
    if not (os.environ.get('GITHUB_REPOSITORY') == 'teslaeco/WORLDIFACT' and os.environ.get('GITHUB_REF') == 'refs/heads/main'
            and os.environ.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and os.environ.get('GITHUB_RUN_ATTEMPT') == '1'
            and os.environ.get('ARTIFACT_BUCKET') == 'worldifact-artifacts'):
        raise SystemExit('READ_ONLY_CONTEXT_REQUIRED')
    try:
        value = diagnose(ReadOnly(Provider(os.environ.get('RUNPOD_API_KEY',''))), S3Store.from_env())
        Path('dragon-v2-preflight.json').write_text(json.dumps(value, indent=2)+'\n')
        print(json.dumps(value))
    except Exception:
        raise SystemExit('READ_ONLY_DIAGNOSTIC_UNCONFIRMED') from None
