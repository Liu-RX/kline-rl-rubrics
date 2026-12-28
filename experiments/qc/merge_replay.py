"""Frozen P0 paid ledger replay, no label input."""
from .merge_run import ROOT,HOME,OUT,read,save,run,ThreadPoolExecutor
from .visual_delta import adjudicate,apply,ranges
import sys,time,traceback
P0=HOME/'p0_150'
def replay(stage):
    out=ROOT/'paired'/stage
    run.OUT=out
    run.configure()
    manifest=read(P0/'official.json')
    pages=read(OUT/'pages.json')
    def one(k):
        run.api.worker.key,run.api.worker.seq=k,0
        f=out/'results'/(k+'.json')
        if f.exists():return
        start=time.monotonic()
        prev=ROOT/'paired'/stage[:-1]/'results'/f.name
        d=read(prev if len(stage)>1 else P0/manifest[k]['result'])
        p=pages[k];folder=out/'checks'/k
        for trial in range(3):
            try:
                s=stage[-1]
                src=ROOT/s/k
                if s=='C':
                    from .directed import collect
                    collect(d,{a:ROOT/a/k for a in 'AB'},P0/'supplemental/B'/k,src)
                hints=ranges(src) if s=='A' else read(src/'observations.json')['hints']
                q=p['query']
                result=adjudicate(run.api.ask,q,src,folder,hints)
                r=apply(run.api.ask,q,d,result,folder,s)
                r['visualDelta'][s].update(seconds=time.monotonic()-start,retries=trial)
                save(f,r)
                print(k,len(hints),len(result['checks']),r['score'],flush=True)
                return
            except Exception:traceback.print_exc()
        raise ValueError(k)
    with ThreadPoolExecutor(16) as pool:list(pool.map(one,read(ROOT/'split.json')['sealed50']))
if __name__=='__main__':replay(sys.argv[1])
