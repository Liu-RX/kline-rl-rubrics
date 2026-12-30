from .trio_test import root,read,save,D,ThreadPoolExecutor
from .next100 import configure,run
from .row_review import review
from kline.scoring.formal_reward import reprice
import os
configure('B')
os.environ['QC_STRICT_EXTRA']='1'
run.api.home=root/'neon'
def one(job):
    k,mode=job
    name=k+'-'+mode
    f=root/'neon'/(name+'.json')
    if f.exists():return
    run.api.worker.key,run.api.worker.seq=name,0
    d=read(D/'B/reviewed/results'/(k+'.json'))
    reprice(d,policy='B')
    before=d['score']
    r=review(d,run.api.ask,root/'neon',name,root/k/(mode+'.html'))
    save(f,dict(before=before,after=r['score'],audit=r['stateReview']['row']))
    print(name,before,r['score'])
if __name__=='__main__':
    keys=[k for k in read(root/'manifest.json') if (root/k/'shifted.mark.json').exists() and len(read(root/k/'shifted.mark.json'))==2][:3]
    with ThreadPoolExecutor(8) as pool:list(pool.map(one,[(k,m) for k in keys for m in ['split','shifted','original','repaired']]))
