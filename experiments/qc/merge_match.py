"""Post-judgment issue matching only. No imports from here in the judge."""
from .merge_run import ROOT,OUT,HOME,run,save,read,ThreadPoolExecutor
from . import p0_batch_report as audit
from .visual_delta import digest
import time

def paid(d):
    return {a['id']:' '.join(dict.fromkeys([a['why'],a['review']])) for a in d['ledger'] if a['points']>0}

def match():
    dest=ROOT/'independent'
    run.OUT=audit.OUT=dest
    run.configure()
    refs={p['k']:p['labels'] for p in read(HOME/'p0_150/report.json')['pages']}
    def one(k):
        f=ROOT/'sealed/full'/(k+'.json')
        while not f.exists():time.sleep(4)
        before=read(OUT/'reviewed/results'/f.name)
        after=read(f)
        save(dest/'seal'/f.name,dict(before=digest(before),after=digest(after)))
        pairs=audit.align(k,refs[k],paid(before),paid(after))
        save(dest/'matches'/f.name,pairs)
    with ThreadPoolExecutor(20) as pool:list(pool.map(one,read(ROOT/'split.json')['sealed50']))
if __name__=='__main__':match()
