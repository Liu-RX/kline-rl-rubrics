"""Launch independent formal stages against frozen archives."""
import sys,os
from concurrent.futures import ThreadPoolExecutor
from . import real50 as data,eight_run as run
from .real50 import HOME,save,read
OUT=HOME/'p0_150'
def draw():
    data.OUT=HOME/'p0fresh100'
    data.draw([('fail',100)],20270103,True,queries=read(data.OUT/'source.json'))
    prior=read(HOME/'sealed50/pages.json')
    new=read(data.OUT/'pages.json')
    pages={**prior,**new}
    assert len(pages)==len({p['query'] for p in pages.values()})==150
    save(OUT/'pages.json',pages)
    save(OUT/'inputs.json',{k:p['path'] for k,p in pages.items()})
    for lib in ('echarts.min.js','echarts-5.5.1.min.js'):
        if not (OUT/lib).exists():(OUT/lib).symlink_to(HOME.parent/lib)
def main(mode):
    run.OUT=OUT
    if mode=='draw':return draw()
    if mode in ('B','C'):
        from .supplemental import batch
        return batch(OUT,mode)
    if mode=='review':
        from .supplemental import review_all
        return review_all(OUT)
    if mode=='generate':
        with ThreadPoolExecutor(int(os.getenv('QC_GENERATORS',42))) as pool:
            list(pool.map(run.generate,[(p['q'],p['query']) for p in read(OUT/'pages.json').values()]))
    elif mode=='agent':run.agents()
    elif mode in ('visual','final'):
        # Keep the paired baseline separate. The review stage writes the official score.
        if mode=='final':os.environ['QC_DEFER_REVIEW']='1'
        run.stage(mode)
    else:raise ValueError(mode)
if __name__=='__main__':main(sys.argv[1])
