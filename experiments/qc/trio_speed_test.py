"""Fresh impact checks on four real pages, then read back in a new process."""
from .trio_prefetch import *
from .next100 import configure
from .merge_run import HOME
import time,sys
root=HOME/'trio200'
configure('B')
out=root/'speed'/os.environ['QC_TRIO_LAUNCH']
pages=dict(list(read(root/'base/pages.json').items())[:4])
save(out/'pages.json',pages)
start=time.monotonic()
batch(out)
print('seconds',round(time.monotonic()-start,2))
for k in pages:
    assert not read(out/'final/impact'/k/'prepared.json')['impact'].get('error')
