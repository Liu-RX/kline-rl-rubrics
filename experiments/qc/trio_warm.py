"""Prepare later browser captures while Neon processes earlier pages."""
from .merge_run import HOME,read,ThreadPoolExecutor
from .rescue import capture
import sys
d=HOME/'trio200'/sys.argv[1]/'B'
def one(job):
    k,p=job
    if (d/'supplemental/B'/k).exists():return
    try:capture(job,d/'supplemental')
    except Exception as e:print(k,type(e).__name__)
with ThreadPoolExecutor(3) as pool:
    list(pool.map(one,reversed(list(read(d/'pages.json').items())[36:])))
