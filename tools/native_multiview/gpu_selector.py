"""Select owned RunPod GPUs from a CURRENT authenticated catalogue.

Only planning: no provider API calls, model downloads, endpoint writes or charges.
L4 is valid for masks/preprocessing but NOT for large 4-view full reconstruction
until an actual OOM/performance benchmark demonstrates feasibility.
Run one candidate at a time; providers must independently enforce billing limits.
"""
from __future__ import annotations
import math
import re
from dataclasses import dataclass

class NotQualified(ValueError):
    pass

GPU_RULES = {
    "L4": {"memory_gb": 24, "cuda_cc": (8, 9), "hourly_ceiling": 1.50},
    "A100": {"memory_gb": 80, "cuda_cc": (8, 0), "hourly_ceiling": 3.50},
    "H100": {"memory_gb": 80, "cuda_cc": (9, 0), "hourly_ceiling": 6.00},
}
PROFILE_TARGETS = {
    "MASKS": ("L4", "A100", "H100"),
    "MULTIVIEW_4": ("A100", "H100"),
    "HIGH_DENSITY_REFINEMENT": ("H100", "A100"),
}

@dataclass(frozen=True)
class GpuQuote:
    gpu_class: str
    sku: str
    hourly_usd: float
    expected_minutes: int
    modeled_cost_usd: float
    cap_usd: float
    stage: str = "QUOTED_NO_PROVIDER_WRITE"


def choose_gpu(catalogue: dict, *, stage: str, max_usd: float,
               expected_minutes: int, min_vram_gb: int | None = None) -> GpuQuote:
    if stage not in PROFILE_TARGETS:
        raise NotQualified("UNREVIEWED_PIPELINE_STAGE")
    if type(max_usd) not in (int,float) or not math.isfinite(max_usd) or not 0 < max_usd <= 6:
        raise NotQualified("UNSAFE_COST_CEILING")
    if type(expected_minutes) is not int or not 1 <= expected_minutes <= 45:
        raise NotQualified("UNSAFE_GPU_EXECUTION_WINDOW")
    if (not isinstance(catalogue,dict) or
        not isinstance(catalogue.get("gpus"),list) or
        not 1 <= len(catalogue["gpus"]) <= 300):
        raise NotQualified("CATALOGUE_NOT_VERIFIED")
    prices=[]
    for obj in catalogue["gpus"]:
        if not isinstance(obj,dict):
            continue
        sku = obj.get("id") or obj.get("name") or ""
        if not isinstance(sku,str):
            continue
        for rank,kind in enumerate(PROFILE_TARGETS[stage]):
            rule=GPU_RULES[kind]
            # Prefer an exact SKU token; never mistake A100 for H100.
            if not re.search(r"(?<![A-Z0-9])"+kind+r"(?![A-Z0-9])",sku,re.I):
                continue
            memory=obj.get("memory")
            if type(memory) not in (float,int) or memory < rule["memory_gb"]:
                continue
            if min_vram_gb is not None and memory < min_vram_gb:
                continue
            rate=(obj.get("price") or {}).get("serverless")
            if type(rate) not in (float,int) or not math.isfinite(rate) or not 0 < rate <= rule["hourly_ceiling"]:
                continue
            if obj.get("availability") not in ("HIGH","MEDIUM","LOW"):
                continue
            # Include at least five minutes overhead for start/tear-down.
            estimated=(expected_minutes+5)*float(rate)/60
            if estimated > max_usd:
                continue
            prices.append((estimated,rank,sku,kind,float(rate)))
    if not prices:
        raise NotQualified("NO_PRICED_QUALIFIED_GPU_UNDER_BUDGET")
    # Cheapest projected option; use stage priority only to break close ties.
    _,_,sku,kind,rate=min(prices)
    return GpuQuote(kind,sku,rate,expected_minutes,
                    round((expected_minutes+5)*rate/60,4),float(max_usd))


def recommend_split(catalogue: dict, *, max_usd: float=6) -> dict:
    """Separately priced stages; does NOT authorize multiple paid jobs."""
    return {
        "masks":choose_gpu(catalogue,stage="MASKS",max_usd=max_usd,expected_minutes=8),
        "fourView":choose_gpu(catalogue,stage="MULTIVIEW_4",max_usd=max_usd,
                              expected_minutes=25,min_vram_gb=72),
        "refinement":choose_gpu(catalogue,stage="HIGH_DENSITY_REFINEMENT",
                                 max_usd=max_usd,expected_minutes=35,min_vram_gb=72),
    }
