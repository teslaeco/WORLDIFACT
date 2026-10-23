"""One owner-authorized NATIVE TEXT->3D Earth H100 attempt; never retries or changes a customer account.

Reuse the fixed proven Shap-E engine/provider/operator, model license, GPU
cap, one-shot R2 claims, immutable originals and targeted endpoint cleanup.
THIS IS EXPERIMENTAL GAME GEOMETRY, NOT a realistic layered 8K world.
"""
import os,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'tools/runpod_worker'))
from tools.general3d import native_text_h100_once as core
from native_text_shap_e import validate,REVISION

CONFIRM='ONE-NATIVE-EARTH-H100-MAX-6USD'
EARTH_PROMPT=(
    'Generate a single complete spherical globe planet Earth with clear blue oceans, '
    'green and brown continent relief, white polar caps and a delicate cloud appearance. '
    'One standalone full-body globe silhouette, centered in a 3D coordinate system. '
    'No flat disks, labels, text, people or background. '
    'This is an experimental TEXT-to-3D Shap-E GAME mesh only; '
    'accurate coastlines, separate atmosphere and 8K textures are not guaranteed.'
)

def native_earth_job(identity,now):
    return validate({
      'revision':REVISION,
      'jobId':identity['job'],
      'scope':identity['scope'],
      'subject':'earth',
      'prompt':EARTH_PROMPT,
      'seed':42,
      'expiresAt':now+3_600_000,
    },now)

def configure_one_earth():
    core.CONFIRM=CONFIRM
    core.PROMPT=EARTH_PROMPT
    core.native_job=native_earth_job

if __name__=='__main__':
    configure_one_earth()
    if len(sys.argv)==2 and sys.argv[1]=='--reconcile-cleanup':
        if not core.cleanup_only(os.environ):raise SystemExit(2)
    elif len(sys.argv)==1:
        r=core.run(os.environ)
        if r['status']!='GAME_EXPERIMENTAL_REVIEW_REQUIRED' or r.get('durableReceiptCreated') is not True:
            raise SystemExit(2)
    else:raise SystemExit('UNREVIEWED_ARGS')
