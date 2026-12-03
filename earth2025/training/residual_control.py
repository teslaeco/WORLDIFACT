"""A separate low-dimensional DSM geometry/optical residual benchmark; no WORLDIFACT weights involved."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent
def collect(folder,splits):
    rows=[]
    for path in sorted(folder.glob("*.json")):
        meta=json.loads(path.read_text())
        if meta["split"] not in splits: continue
        with np.load(path.with_suffix(".npz")) as d: dem,scl,rgb=d["dsm"],d["scl"],d["rgb"]
        coarse=dem.reshape(4,8,4,8).mean(axis=(1,3))
        lum=rgb[0]*0.2126+rgb[1]*0.7152+rgb[2]*0.0722
        for i in range(16):
            by,bx=divmod(i,4);y,x=8*by+(3*i+1)%8,8*bx+(5*i+2)%8
            if scl[y,x] not in (4,5,11):continue
            yy,xx=np.clip((np.array([y,x])-3.5)/8,0,3)
            y0,x0=int(yy),int(xx);y1,x1=min(3,y0+1),min(3,x0+1)
            fy,fx=yy-y0,xx-x0
            bilinear=(1-fy)*((1-fx)*coarse[y0,x0]+fx*coarse[y0,x1])+fy*((1-fx)*coarse[y1,x0]+fx*coarse[y1,x1])
            nb=[coarse[max(0,by-1),bx],coarse[min(3,by+1),bx],coarse[by,max(0,bx-1)],coarse[by,min(3,bx+1)]]
            light=lum[y,x]-lum[8*by:8*by+8,8*bx:8*bx+8].mean()
            dx=(x%8-3.5)/8;dy=(y%8-3.5)/8
            features=[coarse[by,bx]-bilinear, np.mean(nb)-coarse[by,bx], light, light*np.std(nb)/100,
                      dx*(nb[3]-nb[2]),dy*(nb[1]-nb[0])]
            rows.append((meta["name"],meta["scene"],meta["split"],i,features,dem[y,x]-bilinear))
    return rows
def design(rows):
    return np.array([x[4] for x in rows]),np.array([x[5] for x in rows])
def metric(err):
    return {"n":len(err),"rmse_m":float(np.sqrt(np.mean(err**2))),"mae_m":float(np.mean(abs(err)))}
def fit():
    tr=collect(ROOT/"observations",{"train"});va=collect(ROOT/"observations",{"validation"})
    x,y=design(tr);v,w=design(va)
    mean=x.mean(0);sd=x.std(0);sd[sd<1e-9]=1
    x=(x-mean)/sd;v=(v-mean)/sd
    # Lambda and residual blending are selected on validation only, including no correction.
    candidates=[]
    for lam in (1,10,100,1000):
        beta=np.linalg.solve(x.T@x+lam*np.eye(x.shape[1]),x.T@(y-y.mean()))
        for blend in (0,0.25,0.5,1):
            pred=blend*(v@beta+y.mean())
            candidates.append((metric(pred-w)["rmse_m"],lam,blend,beta))
    score,lam,blend,beta=min(candidates,key=lambda t:t[0])
    config={"mean":mean.tolist(),"sd":sd.tolist(),"beta":beta.tolist(),"intercept":float(y.mean()),"ridge":lam,
            "blend":blend,"val_rmse_m":score,"uncorrected_val":metric(w),"train_n":len(tr),
            "selection":"Fixed grid (lambda 1,10,100,1000; blend 0,.25,.5,1); validation RMSE; first for ties.",
            "predeclared_test":["flinders","naukluft","oman"],"holdout_month":"2025-12","model":"separate six-feature linear ridge residual over coarse bilinear interpolation"}
    (ROOT/"residual-selected.json").write_text(json.dumps(config,indent=2))
    print("Selected",lam,blend,score)
def test():
    cfgpath=ROOT/"residual-selected.json";cfg=json.loads(cfgpath.read_text())
    rows=collect(ROOT/"december-holdout",{"independent-test"})
    assert len({r[0] for r in rows})>=2
    assert set(r[0] for r in rows).issubset(cfg["predeclared_test"])
    x,y=design(rows);x=(x-np.asarray(cfg["mean"]))/cfg["sd"]
    p=cfg["blend"]*(x@cfg["beta"]+cfg["intercept"])
    sites=sorted({r[0] for r in rows})
    report={"selected_config_sha256":hashlib.sha256(cfgpath.read_bytes()).hexdigest(),"sites":sites,
            "scope":"new December 2025 sites only; same-source DSM coarsening; no use in model selection",
            "bilinear":metric(y),"residual":metric(p-y),"by_scene":{}}
    for name in sites:
        mask=np.array([r[0]==name for r in rows])
        report["by_scene"][name]={"bilinear":metric(y[mask]),"residual":metric((p-y)[mask])}
    (ROOT/"residual-december-test.json").write_text(json.dumps(report,indent=2));print(report)
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("mode",choices=["fit","test"]);args=ap.parse_args()
    fit() if args.mode=="fit" else test()
