"""Replay frozen pages without giving the inspector historical verdicts or labels."""
import sys
from .sealed50 import OUT,run,read
from .real50 import save
from .impact import inspect,finish_measurements
from concurrent.futures import ThreadPoolExecutor

DEST=OUT/'validity'
def replay(item):
    key,p=item
    folder=DEST/key
    dest=folder/'result.json'
    refresh='--refresh-review' in sys.argv
    if dest.exists() and not refresh:return
    run.api.worker.key,run.api.worker.seq=key,0
    if refresh and dest.exists():
        result=read(dest)
        check=result['coverage']['overlayMeasurement']
        if not check.get('frames'):return
        if 'review' in check:save(folder/'previous_review.json',check.pop('review'))
    else:
        result=inspect(p['path'],p['query'],folder,hover_only=True)
    finish_measurements(result,folder,run.api.ask)
    save(dest,result)
    print(key,result['coverage']['overlayMeasurement'].get('review',{}).get('status'),flush=True)

if __name__=='__main__':
    run.OUT=DEST
    run.configure()
    with ThreadPoolExecutor(16) as pool:
        list(pool.map(replay,read(OUT/'pages.json').items()))
