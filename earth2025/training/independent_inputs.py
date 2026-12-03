"""Acquire a third, previously unseen set of December locations for an independent small baseline."""
from pathlib import Path
import concurrent.futures
import observations

if __name__=="__main__":
    observations.ROOT=Path(__file__).resolve().parent/"december-holdout"
    observations.ROOT.mkdir(exist_ok=True)
    places=[("flinders",138.604,-31.494,"independent-test","12"),
            ("naukluft",16.125,-24.274,"independent-test","12"),
            ("oman",57.341,23.252,"independent-test","12")]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for entry,future in zip(places,[pool.submit(observations.fetch,p) for p in places]):
            try:future.result()
            except Exception as error:print("excluded",entry[0],repr(error),flush=True)
