"""Sealed archive batch, separate scores, independent references and impact checks."""
from . import real50 as base,eight_run as run
from .real50 import HOME,read,save,ThreadPoolExecutor,sys,os,time,inspect
OUT=HOME/'blind50'
def main(mode):
    base.OUT=run.OUT=OUT
    if mode=='draw':
        base.draw([('fail',50)],20261229)
        for lib in ('echarts.min.js','echarts-5.5.1.min.js'):
            if not (OUT/lib).exists():(OUT/lib).symlink_to(HOME.parent/lib)
        return
    pages=read(OUT/'pages.json')
    run.configure()
    def probe(k):
        f=OUT/'impact'/k/'result.json'
        if f.exists():return
        p=pages[k]
        run.api.worker.key,run.api.worker.seq=k,0
        save(f,inspect(p['path'],p['query'],f.parent,ask=run.api.ask))
        print('impact',k,flush=True)
    if mode=='impact':
        run.api.home=OUT/'impact'
        with ThreadPoolExecutor(7) as ex:list(ex.map(probe,pages))
    elif mode=='views':
        from . import real50_views
        real50_views.OUT=OUT
        with ThreadPoolExecutor(6) as ex:list(ex.map(real50_views.views,pages))
    elif mode=='generate':
        with ThreadPoolExecutor(50) as ex:list(ex.map(run.generate,[(k,p['query']) for k,p in pages.items()]))
    elif mode=='agent':run.agents()
    else:run.stage(mode)
if __name__=='__main__':main(sys.argv[1])
