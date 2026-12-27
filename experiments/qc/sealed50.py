"""Independent held-out archive. Gold stays outside the evaluation functions."""
from . import real50 as base, eight_run as run
from .real50 import HOME,read,ThreadPoolExecutor,sys
OUT=HOME/'sealed50'
def main(mode):
    base.OUT=run.OUT=OUT
    if mode=='draw':
        base.draw([('fail',50)],20261231,inventory_pool=True)
        for lib in ('echarts.min.js','echarts-5.5.1.min.js'):
            if not (OUT/lib).exists():(OUT/lib).symlink_to(HOME.parent/lib)
    elif mode=='generate':
        with ThreadPoolExecutor(50) as pool:
            list(pool.map(run.generate,[(k,p['query']) for k,p in read(OUT/'pages.json').items()]))
    elif mode=='agent':run.agents()
    elif mode in ('visual','final'):run.stage(mode)
    else:raise ValueError(mode)
if __name__=='__main__':main(sys.argv[1])
