"""Calculate a deterministic bilinear DSM baseline from data available to each model input."""
import json
import numpy as np
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def compare():
    residuals={s:[] for s in ("train","validation","test")}
    for path in sorted((ROOT/"observations").glob("*.json")):
        site=json.loads(path.read_text())
        with np.load(path.with_suffix(".npz")) as d: elev,quality=d["dsm"],d["scl"]
        coarse=elev.reshape(4,8,4,8).mean(axis=(1,3))
        for i in range(16):
            a,b=divmod(i,4)
            y,x=8*a+(3*i+1)%8,8*b+(5*i+2)%8
            if quality[y,x] not in (4,5,11):continue
            # Coarse-grid block-centre linear interpolation; boundary values held constant.
            yy,xx=np.clip((np.array([y,x])-3.5)/8,0,3)
            y0,x0=int(yy),int(xx); y1,x1=min(3,y0+1),min(3,x0+1)
            fy,fx=yy-y0,xx-x0
            v=(1-fy)*((1-fx)*coarse[y0,x0]+fx*coarse[y0,x1])+fy*((1-fx)*coarse[y1,x0]+fx*coarse[y1,x1])
            residuals[site["split"]].append(v-elev[y,x])
    out={}
    for group,err in residuals.items():
        e=np.asarray(err)
        out[group]={"n":len(e),"rmse_m":float((e**2).mean()**0.5),"mae_m":float(np.abs(e).mean())}
    return out
if __name__=="__main__":
    (ROOT/"bilinear-baseline.json").write_text(json.dumps(compare(),indent=2))
