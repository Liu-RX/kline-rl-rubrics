"""Paired replay on sealed, label-free decision ledgers."""
from .general_run import DEST,source,read,save,run,ThreadPoolExecutor
from .merge_match import digest
from . import quality
import os,sys
OUT=DEST.parent/'quality'
def one(k):
    run.api.worker.key,run.api.worker.seq=k,0
    name=k+'.json'
    d=read(DEST/'paired/results'/name)
    assert digest(d)==read(DEST/'paired/seal'/name)
    for task in tasks:
        f=OUT/task/name
        if f.exists():d=read(f);continue
        page=read(source(k)/'pages.json')[k]['path']
        d=getattr(quality,task)(d,run.api.ask,DEST/'all/supplemental',k,page)
        save(f,d)
        print(k,task,d['score'],flush=True)
if __name__=='__main__':
    tasks=sys.argv[1:]
    os.environ.setdefault('QC_REQUEST_TIMEOUT','70')
    run.OUT=OUT/tasks[-1]
    run.configure()
    keys=[f.stem for f in (DEST/'paired/results').glob('*.json')]
    with ThreadPoolExecutor(22) as pool:list(pool.map(one,sorted(keys,key=lambda k:not (OUT/tasks[0]/(k+'.json')).exists())))
