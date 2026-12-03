"""Make a new independent 53-layer WORLDIFACT 16B initialization from the archived 47-layer R10 checkpoint."""
import gc
import hashlib
import json
import os
import sys
from pathlib import Path
import torch

ROOT = Path(os.environ.get("EARTH_TRAIN_ROOT", Path(__file__).resolve().parent))
ARCHIVE = Path(os.environ["WORLDIFACT_ARCHIVE"])
BASE = ARCHIVE / "r9-width32-init-20261120"
UPDATE = ARCHIVE / "r10-multiview-20261120/training/latest.pt"
SESSION = ARCHIVE / "reconstruction-r7-20261119/session"
sys.path.insert(0, str(SESSION))
from surface_flow import WorldifactSurfaceFlow, SurfaceFlowConfig

def sha(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def dump(path, doc):
    tmp = path.with_suffix(".partial")
    tmp.write_text(json.dumps(doc, indent=2))
    tmp.replace(path)

def parent_state(name):
    tensors = torch.load(BASE / "shards" / (name + ".pt"), weights_only=True, mmap=True)
    if name == "blocks.46":
        fine = torch.load(UPDATE, weights_only=True, mmap=True)
        for key, value in fine["parameters"].items():
            tensors["mlp.2." + key] = value
    return tensors

def source_for(name):
    if name.startswith("blocks."):
        layer = int(name.split(".")[1])
        return f"blocks.{(layer * 46 + 26) // 52}"
    return name

def crop_tensor(key, orig, shape):
    if list(orig.shape) == list(shape):
        return orig.clone()
    # Adaptive modulation and QKV rows represent several distinct packed projections.
    groups = 6 if ".modulation." in key else 3 if ".qkv." in key else 2 if key.startswith("final_modulation.") else 1
    if orig.ndim == 2:
        take = orig.reshape(groups, orig.shape[0]//groups, orig.shape[1])
        return take[:, :shape[0]//groups, :shape[1]].contiguous().reshape(shape).clone()
    take = orig.reshape(groups, orig.shape[0]//groups)
    return take[:, :shape[0]//groups].contiguous().reshape(shape).clone()

def main():
    torch.set_num_threads(2)
    out = ROOT / "init16"
    (out / "shards").mkdir(parents=True, exist_ok=True)
    index = json.loads((BASE / "weights-index.json").read_text())
    cfg = {**index["provenance"]["config"], "hidden_size":4096, "depth":53, "num_heads":32,
           "name":"worldifact-surface-flow-16b", "target_parameters":16000000000}
    model = WorldifactSurfaceFlow(SurfaceFlowConfig.from_dict(cfg), device="meta")
    manifest = {"kind":"new-16B-initialization-from-R10-32B-crop-and-depth-remap", "config":cfg,
                "parent_index_sha256":sha(BASE / "weights-index.json"), "parent_last_mlp_sha256":sha(UPDATE), "shards":{}}
    names = ["input_projection","time_mlp","reference_encoder","final_modulation","output_projection"] + [f"blocks.{i}" for i in range(53)]
    for name in names:
        template = model.get_submodule(name)
        parent = source_for(name)
        filename = out / "shards" / (name + ".pt")
        if not filename.exists():
            inp = parent_state(parent)
            tensors = {k:crop_tensor(name+"."+k, inp[k], v.shape) for k,v in template.state_dict().items()}
            tmp = filename.with_suffix(".pending")
            torch.save(tensors,tmp)
            tmp.replace(filename)
            del tensors, inp
            gc.collect()
        manifest["shards"][name] = {"parent":parent,"sha256":sha(filename),"file":str(filename.relative_to(out)),
                                   "parameters":sum(p.numel() for p in template.parameters())}
        print(name, flush=True)
        dump(out / "progress.json", manifest)
    manifest["total"] = sum(s["parameters"] for s in manifest["shards"].values())
    assert manifest["total"] == 16068809292
    dump(out / "weights-index.json",manifest)
if __name__=="__main__":
    main()
