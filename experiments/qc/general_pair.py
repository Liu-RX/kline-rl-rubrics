"""Isolate the extra full-frame pan check without resampling earlier judgments."""
from .general_run import DEST,ROOT,read,save,source,run,ThreadPoolExecutor
from .general import pan_loss,protect_pan
from .merge_match import digest,paid,audit
from .delivery import contextual
import os,time

def first(k):
    run.api.worker.key,run.api.worker.seq=k,0
    result=pan_loss(source(k)/'supplemental/control'/k,run.api.ask)
    if result:save(DEST/'pairs'/(k+'.json'),result)
def publish():
    run.OUT=audit.OUT=DEST/'paired'
    run.configure()
    pages=read(ROOT/'pages.json')
    def publish_one(k):
        p=pages[k]
        name=k+'.json'
        while not (DEST/'matches'/name).exists():time.sleep(3)
        d=read(DEST/'all/results'/name)
        assert digest(d)==read(DEST/'seal'/name)
        m=read(DEST/'matches'/name)
        pair=DEST/'pairs'/name
        if pair.exists():
            run.api.worker.key,run.api.worker.seq=k,0
            page=read(source(k)/'pages.json')[k]
            d=protect_pan(d,contextual(run.api.ask,page),None,k,read(pair))
        save(run.OUT/'results'/name,d)
        save(run.OUT/'seal'/name,digest(d))
        if d.get('panPair',{}).get('level')=='S0':
            refs=[dict(why=i['issue']) for i in p['issues']]
            m=[t[1] for t in audit.align(k,refs,{},paid(d))]
        save(run.OUT/'matches'/name,m)
    with ThreadPoolExecutor(32) as pool:list(pool.map(publish_one,pages))
if __name__=='__main__':
    import sys
    os.environ.setdefault('QC_REQUEST_TIMEOUT','120')
    if 'publish' in sys.argv:publish()
    else:
        run.OUT=DEST/'pan'
        run.configure()
        with ThreadPoolExecutor(6) as pool:list(pool.map(first,read(ROOT/'release.json')))
