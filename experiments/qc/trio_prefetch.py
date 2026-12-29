"""Run impact checks before rubric judgment. Cache only within one launch."""
import os,json,hashlib
from pathlib import Path
from .trio_lock import exclusive
from .merge_run import read,save,run,ThreadPoolExecutor
from .delivery import contextual

def collect(page,query,folder,ask):
    from .impact import inspect
    from .general import verify_impact
    return verify_impact(ask,folder,inspect(page,query,folder,ask=ask))

def once(page,query,folder,ask,context):
    token=os.environ['QC_TRIO_LAUNCH']
    key=hashlib.sha256(json.dumps([token,context,query,run.api.model,
              run.api.reasoning_effort,hashlib.sha256(Path(page).read_bytes()).hexdigest()]).encode()).hexdigest()
    target=folder/'prepared.json'
    with exclusive(folder,'impact'):
        if target.exists():
            saved=read(target)
            if saved['key']==key:return saved['impact']
        report=collect(page,query,folder,ask)
        if not report.get('error'):save(target,dict(key=key,impact=report))
        return report

def batch(root):
    run.api.home=root/'final'
    def work(job):
        k,p=job
        if (root/'final/results'/(k+'.json')).exists():return
        run.api.worker.key,run.api.worker.seq=k,0
        try:
            once(p['path'],p['query'],root/'final/impact'/k,contextual(run.api.ask,p),p['fingerprint'])
        except Exception as exc:
            print('defer',k,type(exc).__name__)
    with ThreadPoolExecutor(int(os.getenv('QC_PREFETCH_WORKERS','14'))) as pool:
        list(pool.map(work,read(root/'pages.json').items()))
