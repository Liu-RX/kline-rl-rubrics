"""Label-free evidence stages, usable inline or precomputed in batch."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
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
    stamp=root/'B'/k/'input.sha256'
    from .trio_lock import exclusive
    with exclusive(stamp.parent,'shared_capture'):
        if stamp.exists() and stamp.read_text()!=digest:raise ValueError('capture input changed')
        if not stamp.exists() or not (stamp.parent/'observations.json').exists():
            capture(k,p,root)
            stamp.write_text(digest)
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

def _review_with_retries(k, review, ask):
    """Share two retries between bad model replies and whole-page failures."""
    remaining = 2

    def request(*args, **kwargs):
        nonlocal remaining
        while True:
            try:
                return ask(*args, **kwargs)
            except ValueError as exc:
                malformed = isinstance(exc, json.JSONDecodeError) or str(exc) in (
                    'truncated', 'empty model response')
                if not malformed or not remaining:
                    raise
                remaining -= 1
                print('retry request', k, type(exc).__name__, flush=True)

    while True:
        try:
            return review(request)
        except Exception as exc:
            if not remaining:
                print('failed review', k, type(exc).__name__, flush=True)
                raise
            remaining -= 1
            print('retry review', k, type(exc).__name__, flush=True)


def review_all(out):
    from . import eight_run as run
    from kline.scoring.formal_reward import supplement
    root=out/'supplemental'
    run.OUT=out/'reviewed'
    run.configure()
    pending=read(out/'pages.json')
    def one(k,p,src,dest):
        run.api.worker.key,run.api.worker.seq=k,0
        from .delivery import contextual
        def review(ask):
            baseline=read(src)
            if 'supplemental' in baseline:raise ValueError('already reviewed')
            return supplement(baseline,p['path'],p['query'],root,k,contextual(ask,p))
        r=_review_with_retries(k,review,run.api.ask)
        save(dest,r)
        print('reviewed',k,r['score'],flush=True)
    with ThreadPoolExecutor(int(os.getenv('QC_REVIEW_WORKERS','20'))) as pool:
        futures=[]
        while pending:
            # Take the producer state before scanning, so the last files cannot be missed.
            producing=(out/'reviewing').exists()
            for k,p in list(pending.items()):
                src=out/'final/results'/(k+'.json')
                dest=run.OUT/'results'/(k+'.json')
                if dest.exists():del pending[k]
                elif src.exists() and all((root/arm/k/'verdict.json').exists() for arm in ('B','C')):
                    futures.append(pool.submit(one,k,p,src,dest))
                    del pending[k]
            if not producing or not pending:break
            time.sleep(1)
        for f in futures:f.result()
        if pending:raise ValueError(list(pending))
