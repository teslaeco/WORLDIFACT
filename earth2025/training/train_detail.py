"""Train a native output row for DSM detail with both real WORLDIFACT backbones, out of core."""
import argparse
import gc
import json
import time
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from init16 import ARCHIVE, BASE, ROOT, UPDATE, SurfaceFlowConfig, WorldifactSurfaceFlow, dump, parent_state, sha

def dataset():
    rows, xs, images, targets, valids = [], [], [], [], []
    obs = ROOT / "observations"
    for record in sorted(obs.glob("*.json")):
        row=json.loads(record.read_text())
        assert row["s2_acquisition_utc"].startswith("2025-")
        asset = record.with_suffix(".npz")
        assert sha(asset)==row["sha256"]
        with np.load(asset) as data:
            rgb=data["rgb"].astype("float32")/255
            elev=data["dsm"]; quality=data["scl"]
        x=np.zeros((16,36),dtype="f4")
        z=np.zeros(16,dtype="f4")
        valid=np.zeros(16,dtype=bool)
        for i in range(16):
            r,c=divmod(i,4)
            y,xp=8*r+(3*i+1)%8,8*c+(5*i+2)%8
            patch=elev[r*8:r*8+8,c*8:c*8+8]
            coarse=float(patch.mean())
            x[i,0:3]=[xp/15.5-1,1-y/15.5,coarse/3500]
            x[i,6:9]=rgb[:,y,xp]
            for j in [0,1,6,7,8]:
                x[i,12+j]=x[i,j]; x[i,24+j]=1
            z[i]=elev[y,xp]-coarse
            valid[i]=quality[y,xp] in (4,5,11)
        rows.append(row);xs.append(x);images.append(rgb);targets.append(z);valids.append(valid)
    splits={s:[r for r in rows if r["split"]==s] for s in ["train","validation","test"]}
    assert all(len(rs)>=1 for rs in splits.values()) and len(splits["train"])>=2
    assert len({r["scene"] for r in rows})==len(rows)
    for a,b in [("train","validation"),("validation","test")]:
        assert max(r["s2_acquisition_utc"] for r in splits[a]) < min(r["s2_acquisition_utc"] for r in splits[b])
    return rows,*[torch.from_numpy(np.stack(a)) for a in (xs,images,targets,valids)]

def extract(size,rows,xs,images):
    src=ROOT/"init16" if size==16 else BASE
    index=json.loads((src/"weights-index.json").read_text())
    cfg=index.get("config") or index["provenance"]["config"]
    net=WorldifactSurfaceFlow(SurfaceFlowConfig.from_dict(cfg),device="meta")
    out=ROOT/f"run{size}"
    out.mkdir(exist_ok=True)
    identity={"model":size,"base_index_sha256":sha(src/"weights-index.json"),"data":[r["sha256"] for r in rows],
              "feature_code_sha256":sha(Path(__file__)), "r10_overlaid_sha256":sha(UPDATE)}
    print("identity",identity,flush=True)
    progress=out/"features-progress.pt"
    modules_verified=[]
    def read(name):
        row=index["shards"][name]
        path=src/row["file"]
        if sha(path)!=row["sha256"]: raise ValueError("Shard hash mismatch "+name)
        modules_verified.append(name)
        states=parent_state(name) if size==32 else torch.load(path,weights_only=True,mmap=True)
        module=net.get_submodule(name)
        module.load_state_dict(states,assign=True)
        module.float().requires_grad_(False)
        return module
    embed_out=out/"features.pt"
    if embed_out.exists():
        feat=torch.load(embed_out,weights_only=True)
        if feat["identity"]!=identity: raise ValueError("Mismatching feature cache")
        return feat
    with torch.no_grad():
        if progress.exists():
            state=torch.load(progress,weights_only=True)
            if state["identity"]!=identity: raise ValueError("Mismatching partial cache")
            h,cond,start,modules_verified=state["h"],state["cond"],state["start"],state["verified"]
        else:
            h=read("input_projection")(xs)
            cond=read("time_mlp")(net.time_features(torch.full((len(rows),),0.5)))
            cond=cond+read("reference_encoder")(images,torch.ones(len(rows),dtype=torch.bool))
            start=0
        for i in range(start,cfg["depth"]):
            begin=time.monotonic()
            layer=read(f"blocks.{i}")
            h=layer(h,cond,None)
            net.blocks[i]=torch.nn.Identity()
            del layer
            gc.collect()
            if not torch.isfinite(h).all(): raise ValueError(f"Nonfinite features at layer {i}")
            if i%4==3 or i+1==cfg["depth"]:
                tmp=progress.with_suffix(".pending")
                torch.save({"h":h,"cond":cond,"start":i+1,"identity":identity,"verified":modules_verified},tmp);tmp.replace(progress)
            print("executed",i,"seconds",round(time.monotonic()-begin,2),flush=True)
        shift,scale=read("final_modulation")(F.silu(cond)).chunk(2,-1)
        h=F.layer_norm(h,(cfg["hidden_size"],),eps=1e-6)*(1+scale[:,None])+shift[:,None]
        proj=read("output_projection")
        feat={"h":h,"base_w":proj.weight[2].clone(),"base_b":proj.bias[2].clone(),"identity":identity,
              "verified":modules_verified,"total":sum(r["parameters"] for r in index["shards"].values()),
              "ref_params":index["shards"]["reference_encoder"]["parameters"]}
        tmp=embed_out.with_suffix(".pending");torch.save(feat,tmp);tmp.replace(embed_out)
    return feat

def fit(size,rows,data,z,valid):
    torch.manual_seed(32516)
    out=ROOT/f"run{size}"
    h=data["h"]; base_w=data["base_w"];base_b=data["base_b"]
    # Treat the native Z projection with a defined 50 m/output-unit scaling as an uncalibrated DSM detail head.
    # Other eleven outputs have no targets in this experiment.
    scale=50.
    row=torch.nn.Parameter(base_w.clone());bias=torch.nn.Parameter(base_b.clone())
    def result(): return (h@row+bias)*scale
    masks={s:torch.tensor([r["split"]==s for r in rows])[:,None] & valid for s in ["train","validation","test"]}
    def scores(pred):
        ans={}
        for s,m in masks.items():
            e=(pred-z)[m];ans[s]={"n":int(m.sum()),"rmse_m":float(e.square().mean().sqrt()),"mae_m":float(e.abs().mean())}
        return ans
    with torch.no_grad(): before=scores(result());coarse=scores(torch.zeros_like(z))
    optimizer=torch.optim.AdamW([row,bias],lr=0.000025,weight_decay=0)
    # Fixed number of optimizer updates; test set never participates in fitting or selection.
    log=[]
    for step in range(1,121):
        optimizer.zero_grad()
        err=(result()-z)[masks["train"]]
        loss=F.huber_loss(err,torch.zeros_like(err),delta=10.)
        loss.backward(); torch.nn.utils.clip_grad_norm_([row,bias],50,error_if_nonfinite=True)
        optimizer.step()
        if step==1 or step%20==0:log.append({"step":step,"train_huber_m2":float(loss.detach())})
    with torch.no_grad():
        pred=result(); after=scores(pred)
        ckpt=out/"elevation-row.pt"
        torch.save({"key":"output_projection, native Z row index 2, FP32","row":row.detach(),"bias":bias.detach(),"identity":data["identity"],"scale_m":scale},ckpt)
        loaded=torch.load(ckpt,weights_only=True)
        assert torch.equal((h@loaded["row"]+loaded["bias"])*scale,pred)
        changed=int((base_w!=row).sum()+(base_b!=bias).sum())
        assert changed>0
        by_site=[]
        for i,r in enumerate(rows):
            e=(pred[i]-z[i])[valid[i]]
            by_site.append({"name":r["name"],"split":r["split"],"scene":r["scene"],"count":len(e),"mae_m":float(e.abs().mean()),"rmse_m":float(e.square().mean().sqrt())})
    report={"mode":"native output projection Z-row adaptation, all archived backbone blocks executed and frozen",
       "total_parameters_in_loaded_modules":data["total"],"backbone_excluding_rgb_encoder":data["total"]-data["ref_params"],
       "trained_parameter_elements":row.numel()+bias.numel(),"numerically_changed_elements":changed,"feature_layers_verified":data["verified"],
       "steps":120,"optimizer":"AdamW float32 (fixed schedule); full-batch Huber; LR 2.5e-5; clip 50", "runpod_job_started":False,
       "selector":"fixed 120 steps, no validation/test tuning","source":data["identity"],"coarse_baseline":coarse,"native_before":before,"after":after,
       "per_site_after":by_site,"training_trace":log,"checkpoint_sha256":sha(ckpt),"features_sha256":sha(out/"features.pt"),"data_records":rows,
       "round_trip_exact":True,"scientific_scope":"Selected 2025 cloud-screened Sentinel-2 scenes and static DSM; same-source synthetic coarsening benchmark, not independent field validation, water flow, cloud tomography or global accuracy."}
    dump(out/"metrics.json",report)
    print(json.dumps({k:report[k] for k in ("total_parameters_in_loaded_modules","trained_parameter_elements","numerically_changed_elements","coarse_baseline","native_before","after","checkpoint_sha256")}),flush=True)
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("size",type=int,choices=[16,32]);a=ap.parse_args()
    torch.set_num_threads(2)
    rows,xs,images,z,valid=dataset()
    feat=extract(a.size,rows,xs,images)
    fit(a.size,rows,feat,z,valid)
