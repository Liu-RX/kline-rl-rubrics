"""Label-free evidence stages, usable inline or precomputed in batch."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import os,time,hashlib,json
from . import rescue
from .real50 import save,read
from .browser_budget import limited

@limited
def capture(k,p,root):
    rescue.capture((k,p),root)

def fingerprint(p):
    return hashlib.sha256(p['query'].encode()+b'\0'+Path(p['path']).read_bytes()).hexdigest()

def collect(k,p,root,ask,arm):
    f=root/arm/k/'verdict.json'
    digest=fingerprint(p)
    if f.exists():
        d=read(f)
        if d['inputHash']!=digest:raise ValueError('cache mismatch')
        return d
    capture(k,p,root)
    if arm=='B':d=rescue.judge_b(k,p,ask,root)
    elif arm=='C':
        from .rescue_code import judge_c
        d=judge_c(k,p,ask,root)
    else:raise ValueError(arm)
    if not isinstance(d['issues'],list) or any(
            not a['why'] or not a['refs'] or a['level'] not in ('S0','S1') for a in d['issues']):
        raise ValueError('invalid supplemental issues')
    d['inputHash']=digest
    save(f,d)
    return d

def batch(out,arm):
    from . import eight_run as run
    root=out/'supplemental'
    run.OUT=root/arm
    run.configure()
    def one(job):
        k,p=job
        run.api.worker.key,run.api.worker.seq=k,0
        for i in range(3):
            try:
                d=collect(k,p,root,run.api.ask,arm)
                print('done',k,len(d['issues']),flush=True)
                return True
            except Exception as exc:
                print('retry',k,type(exc).__name__,flush=True)
                time.sleep(1)
        return False
    with ThreadPoolExecutor(int(os.getenv('QC_EXTRA_WORKERS',16))) as pool:
        ok=list(pool.map(one,read(out/'pages.json').items()))
        if not all(ok):raise RuntimeError(ok.count(False))
