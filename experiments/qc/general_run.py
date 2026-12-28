"""Label-free paired replay from frozen evidence and query-specific atomic rules."""
from .merge_run import ROOT,OUT,read,save,run,ThreadPoolExecutor
from .general import review_overlay
from .delivery import contextual
import sys
DEST=ROOT.parent/'general_p0'
def source(k):
    return ROOT/'clean' if k in read(ROOT/'clean/pages.json') else OUT
def baseline(k):
    return read(ROOT/read(ROOT/'release.json')[k]['ledger'])
def one(k,mode):
    run.api.worker.key,run.api.worker.seq=k,0
    dest=DEST/mode/'results'/(k+'.json')
    if dest.exists():return
    src=source(k)
    p=read(src/'pages.json')[k]
    d=baseline(k)
    folder=src/'final/impact'/k
    ask=contextual(run.api.ask,p)
    if mode.startswith('overlay'):
        r=review_overlay(ask,folder,d['impact'])
    else:raise ValueError(mode)
    if r:
        save(dest,r)
        print(k,r.get('level'),r.get('score'),flush=True)
def main(mode,keys):
    run.OUT=DEST/mode
    run.configure()
    with ThreadPoolExecutor(22) as pool:list(pool.map(lambda k:one(k,mode),keys or read(OUT/'pages.json')))
if __name__=='__main__':main(sys.argv[1],sys.argv[2:])
