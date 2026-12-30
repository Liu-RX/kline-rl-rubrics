"""Cache V28 observations before the batch consumes them."""
import sys
from .merge_run import HOME,read,ThreadPoolExecutor
from .merge_live import prepare
from kline.generation.kline_qc_coverage import resolve_plan
root=HOME/'trio200'/sys.argv[1]/'B'
def one(job):
    k,p=job
    src=root/'visual/browser'/k
    dst=src/'extension'
    if dst.exists() or not src.exists():return
    tmp=root/'warm_v28'/k
    try:
        plan=resolve_plan(read(root/'rules'/(k+'.json'))['reward'])
        prepare(tmp,p['path'],p['query'],plan,'ABC',p['fingerprint'])
        if not dst.exists():tmp.rename(dst)
    except Exception as e:print('skip',k,type(e).__name__)
with ThreadPoolExecutor(2) as pool:list(pool.map(one,read(root/'pages.json').items()))
