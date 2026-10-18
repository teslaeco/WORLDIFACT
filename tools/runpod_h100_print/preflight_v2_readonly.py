"""Production-environment H100 V2 credential and previous-artifact read-only audit.

No API POST/DELETE. No secrets, endpoint IDs, model source or signed storage URLs
are logged. This verifies credentials are currently usable, not only referenced
by YAML. It does NOT activate another GPU.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tools.runpod_owner_v3.execute import Provider,CONTROL,rows,inspect
from tools.runpod_h100_print.transfer import configured_client,STORAGE_BUCKET,FIXED_JOB_ID,FIXED_SCOPE
from tools.runpod_h100_print.execute import H100_POOL

MARKER=ROOT/"ops/H100_ROBOT_V2_OWNER_REFERENCE_20261018.json"
REF_SHA="ef78fd74dc8a0974afe280bf89194afbe21694a040363e08596296ee008e9dbe"
GAME_SHA="6b1a00fd87b189850d3f2e208ce946703a94087edac6a4bc98c50512fafce3a7"
GAME_BYTES=159786744
SECRETS=("RUNPOD_API_KEY","ARTIFACT_ACCESS_KEY_ID","ARTIFACT_SECRET_ACCESS_KEY")
VARS=("ARTIFACT_S3_ENDPOINT","ARTIFACT_BUCKET","ARTIFACT_REGION")
SAFE=re.compile(r"[A-Z0-9_]{1,100}")

class ReadOnlyPreflightError(ValueError):
    pass

def require(ok,reason):
    if not ok:raise ReadOnlyPreflightError(reason)

def check_input(marker):
    require(type(marker) is dict and marker.get("schemaVersion")==1
            and marker.get("id")=="h100-robot-v2-owner-reference-20261018"
            and marker.get("status")=="BLOCKED_SOURCE_PRIVATE_TRANSFER_REQUIRED"
            and marker.get("reference",{}).get("sha256")==REF_SHA
            and marker["reference"].get("bytes")==3201424
            and marker["reference"].get("width")==1448
            and marker["reference"].get("height")==1086
            and marker["reference"].get("sourceImageUploadedToR2") is False
            and marker.get("baseline",{}).get("originalGameSha256")==GAME_SHA
            and marker.get("activation",{}).get("runpodPaid") is False
            and marker.get("activation",{}).get("astraPaid") is False,
            "OWNER_NEW_SOURCE_NOT_ADMITTED")

def check_presence(env):
    require(all(type(env.get(key)) is str and len(env[key])>0 for key in SECRETS),
            "MISSING_RUNPOD_OR_R2_SECRET")
    require(all(type(env.get(key)) is str and len(env[key])>0 for key in VARS),
            "MISSING_R2_CONFIGURATION")

def evidence(env, api, store):
    check_presence(env)
    endpoints=rows(api.request(CONTROL,"GET","/v2/serverless"),"endpoints")
    pods=rows(api.request(CONTROL,"GET","/v2/pods"),"pods")
    volumes=rows(api.request(CONTROL,"GET","/v2/network-volumes"),"networkVolumes")
    # The existing audited guard verifies zero Pods/volumes, no always-on
    # workers, and queue health of the existing shared endpoint. This query
    # is read-only and may fail closed if any resource is busy/unknown.
    safe_inventory=inspect(api)
    require(safe_inventory["alwaysOnEndpoints"]==0 and
            safe_inventory["pods"]==0 and safe_inventory["networkVolumes"]==0,
            "ACCOUNT_HAS_PAID_IDLE_GPU_RESOURCE")
    catalog=api.request(CONTROL,"GET","/v2/catalog/gpus?include=AVAILABILITY&product=SERVERLESS&count=1")
    require(type(catalog) is dict and type(catalog.get("gpus")) is list
            and len(catalog["gpus"])<300,"GPU_CATALOG_READ_FAILED")
    matches=[gpu for gpu in catalog["gpus"] if type(gpu) is dict
             and gpu.get("pool")==H100_POOL and gpu.get("memory")==80
             and re.search(r"\bH100\b",str(gpu.get("name","")),re.I)]
    key=f"jobs/{FIXED_SCOPE}/{FIXED_JOB_ID}/outputs/game.glb"
    try: head=store.head_object(Bucket=STORAGE_BUCKET,Key=key)
    except Exception:raise ReadOnlyPreflightError("OLD_GAME_R2_READBACK_UNKNOWN") from None
    require(head.get("ContentLength")==GAME_BYTES
            and head.get("Metadata",{}).get("sha256")==GAME_SHA,
            "OLD_GAME_PRIVATE_STORAGE_CHANGED")
    return {"status":"H100_V2_SECRET_AND_SOURCE_READONLY_CHECK_COMPLETED",
            "secretNamesPresent":[*SECRETS],"r2VarNamesPresent":[*VARS],
            "runpodReadAuthenticated":True,
            "serverlessEndpointCount":len(endpoints),
            "priorQueueIdleVerified":safe_inventory["previousEndpoint"] is not None,
            "alwaysOnEndpointCount":safe_inventory["alwaysOnEndpoints"],
            "podCount":len(pods),"networkVolumeCount":len(volumes),
            "h100CatalogMatches":len(matches),
            "h100PriceAvailabilityNotYetAdmitted":True,
            "oldGameExactPrivateHeadVerified":True,
            "newFootReferencePrivateUploadVerified":False,
            "paidGpuOrAstraPosts":0,"providerWrites":0,
            "unrelatedResourcesModified":False,
            "h100V2ReadyToDispatch":False}

def main():
    check_input(json.loads(MARKER.read_bytes()))
    check_presence(os.environ)
    from tools.runpod_h100_print.transfer import STORAGE_ENDPOINT
    require(os.environ["ARTIFACT_S3_ENDPOINT"].rstrip("/")==STORAGE_ENDPOINT.rstrip("/")
            and os.environ["ARTIFACT_BUCKET"]==STORAGE_BUCKET,
            "R2_TARGET_MISMATCH")
    from tools.runpod_owner_v3.execute import Provider
    api=Provider(os.environ["RUNPOD_API_KEY"])
    client=configured_client(os.environ)
    result=evidence(os.environ,api,client)
    print(json.dumps(result,sort_keys=True))

if __name__=="__main__":
    try:main()
    except Exception as error:
        reason=str(error)
        if not isinstance(error,ReadOnlyPreflightError) or SAFE.fullmatch(reason) is None:
            reason="READONLY_PROVIDER_AUDIT_UNAVAILABLE"
        print(reason,file=sys.stderr)
        raise SystemExit(1) from None
