"""GET-only diagnosis of the fixed Dragon V2 attempt; no provider/storage writes."""
import json, os, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools/runpod_worker'))
from tools.general3d import native_text_h100_once as core
from tools.runpod_owner_v3.execute import Provider, safe_error, CONTROL, rows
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
    for filename in ('operator-create-intent.json','operator-dispatch-claim.json','operator-provider-accepted.json','claim.json','result.json','failure.json'):
        try:
            raw = store.read(f'jobs/native-text-pilot-v1/{SCOPE}/{JOB}/{filename}', 262144)
            report['objects'][filename] = {'present': raw is not None}
        except Exception as error: report['objects'][filename] = {'reason': safe_error(error)}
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
