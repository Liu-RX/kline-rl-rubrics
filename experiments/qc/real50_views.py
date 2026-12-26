from .real50 import *
from .capture import capture
def views(k):
    for _ in range(2):
        try:
            if not (OUT/'instrumented'/k/'dates.json').exists():
                capture(k,evidence=True,base=OUT,narrow_width=760)
            return
        except Exception as e:print('failed',k,type(e).__name__,flush=True)
if __name__=='__main__':
    for lib in ('echarts.min.js','echarts-5.5.1.min.js'):
        if not (OUT/lib).exists():(OUT/lib).symlink_to(HOME.parent/lib)
    with ThreadPoolExecutor(7) as ex:list(ex.map(views,read(OUT/'pages.json')))
