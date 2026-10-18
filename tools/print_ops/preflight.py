"""Read-only provider and original-decoder check for the authorized overnight plan."""
import hashlib,json,os,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from storage import S3Store
from tools.runpod_owner_v3.execute import Provider,inspect,require,safe_error
from tools.runpod_h100_print.execute import gpu_price
from tools.runpod_h100_print.collect import download
SOURCE_PREFIX='jobs/e80449858e15a35a78db978aad3d442f7c7c596a73c488e2631acfeaaa9c3e2d/d64ab0c5-d386-4ac4-8171-18d5b4d13d48/'
SOURCE_SHA='0419092e2fbddee05908eda34f81dea4a3ef99b2a385dff7782a871da30d2daa'
def main():
 plan=json.loads((ROOT/'ops/OVERNIGHT_FDM_PLAN_20261019.json').read_text())
 require(time.time()<plan['deadlineUnix'] and plan['maxPaidJobs']==3 and plan['maxTotalModeledMicroUsd']==12000000,'PLAN_EXPIRED_OR_CHANGED')
 api=Provider(os.environ.get('RUNPOD_API_KEY'));account=inspect(api);price=gpu_price(api)
 require(price['modeledExposureMicroUsd']<=plan['maxModeledMicroUsdPerJob'],'PRICE_EXCEEDS_PLAN')
 store=S3Store.from_env();cleanup=json.loads(store.read(SOURCE_PREFIX+'independent-cleanup.json',262144));require(cleanup['deleted'] is True,'PRIOR_GPU_CLEANUP_REQUIRED')
 item=json.loads(store.read(SOURCE_PREFIX+'checkpoints/raw/decoder.npz.json',262144))['artifact']
 require(item['key']==SOURCE_PREFIX+'raw/decoder.npz' and item['bytes']==156116205 and item['sha256']==SOURCE_SHA,'SOURCE_DECODER_CHANGED')
 with tempfile.TemporaryDirectory(prefix='overnight-preflight-') as tmp:download(store.client,store.bucket,item,Path(tmp)/'decoder.npz')
 report={'providerAuthenticated':True,'account':account,'gpuPrice':price,'priorGpuDeleted':True,'decoderBytesVerified':item['bytes'],'decoderSha256':SOURCE_SHA,'gpuStarted':False,'paidSubmission':False,'checkedAtUnix':time.time(),'githubRunId':os.environ.get('GITHUB_RUN_ID')}
 out=ROOT/'overnight-preflight-proof';out.mkdir();(out/'preflight.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
if __name__=='__main__':
 try:main()
 except Exception as e:print(json.dumps({'state':'BLOCKED','reason':safe_error(e)}));raise SystemExit(1) from None
