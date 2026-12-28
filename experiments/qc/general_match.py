"""Compare against a locked old score only after sealing the new ledger."""
from .general_run import DEST,ROOT,read,save,run,ThreadPoolExecutor
from .merge_match import paid,audit,digest
import time
def match():
    import os
    os.environ.setdefault("QC_REQUEST_TIMEOUT","100")
    pages=read(ROOT/'pages.json')
    run.OUT=audit.OUT=DEST/'matched'
    run.configure()
    def one(k):
        name=k+'.json'
        f=DEST/'all/results'/name
        while not f.is_file():
            if (DEST/'finished').exists():raise ValueError(k)
            time.sleep(5)
        d=read(f)
        save(DEST/'seal'/name,digest(d))
        refs=[dict(why=x['issue']) for x in pages[k]['issues']]
        matches=audit.align(k,refs,{},paid(d))
        save(DEST/'matches'/name,[r[1] for r in matches])
    with ThreadPoolExecutor(32) as pool:list(pool.map(one,pages))
if __name__=='__main__':match()
