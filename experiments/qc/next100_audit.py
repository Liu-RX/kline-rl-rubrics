"""Blind reference search, audit after sealing, and anonymized paired matching."""
from .next100_prepare import D,read,save
from . import fresh_audit as qa
from .merge_match import audit,paid,digest
from concurrent.futures import ThreadPoolExecutor
import os,sys,time

def ref(k):
    return read(D/'refs.json')[k]

def main(mode):
    assert mode in ('blind','A','B','pair')
    arm='A' if mode=='blind' else mode
    qa.PAGES=read(D/'pages.json')
    qa.D=D/arm
    qa.run.OUT=audit.OUT=D/'checks'/mode
    qa.run.configure()
    os.environ.update(QC_REQUEST_TIMEOUT='175',QC_OUTPUT_LIMIT='20000')
    def ready(k):
        name=k+'.json'
        if mode=='blind':return (qa.D/'supplemental/B'/k/'observations.json').exists()
        if mode=='pair':return (D/'refs.json').exists() and all((D/a/'seal'/name).exists() for a in 'AB')
        return (qa.D/'reviewed/results'/name).exists()
    def work(k):
        name=k+'.json'
        target=D/'checks'/mode/'result'/name
        qa.run.api.worker.key,qa.run.api.worker.seq=k,0
        for i in range(5):
            try:
                if mode=='blind':
                    if target.exists():return
                    r=qa.blind(k)
                elif mode=='pair':
                    first,second=('A','B') if int(k,16)%2 else ('B','A')
                    ds=[read(D/a/'reviewed/results'/name) for a in (first,second)]
                    assert all(read(D/a/'seal'/name)==digest(d) for a,d in zip((first,second),ds))
                    pairs=audit.align(k,[dict(why=t['issue']) for t in ref(k)],*[paid(d) for d in ds])
                    r=[dict(zip((first,second),p)) for p in pairs]
                else:
                    d=read(qa.D/'reviewed/results'/name)
                    if target.exists() and read(qa.D/'seal'/name)==digest(d):return
                    save(qa.D/'seal'/name,digest(d))
                    r=qa.inspect(k,d)
                save(target,r)
                print('done',k,flush=True)
                return
            except Exception as e:
                print('retry',k,type(e).__name__,flush=True)
                if i==4:raise
                time.sleep(5)
    pending=set(qa.PAGES)
    with ThreadPoolExecutor(15) as pool:
        tasks=[]
        while pending:
            for k in pending.copy():
                if ready(k):
                    tasks.append(pool.submit(work,k));pending.remove(k)
            if pending:time.sleep(8)
        for f in tasks:f.result()
if __name__=='__main__':main(sys.argv[1])
