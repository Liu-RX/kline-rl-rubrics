"""Run the existing geometry captures before the primary agent finishes."""
from .merge_run import HOME,read,save,ThreadPoolExecutor
from .capture import capture
from .sample import D
from pathlib import Path
import sys,hashlib
d=HOME/'trio200'/sys.argv[1]/'B'
def prepare(job):
    key,p=job
    dst=d/'visual/browser'/key
    if dst.exists():return
    root=d/'warm'/key
    page=Path(p['path']).resolve()
    save(root/'inputs.json',{key:str(page)})
    for name in ('echarts.min.js','echarts-5.5.1.min.js'):
        if (D/name).is_file() and not (root/name).exists():(root/name).symlink_to(D/name)
    try:
        for opts in ({},{'sweep':True},{'sliders':True}):
            capture(key,base=root,geometry=True,narrow_width=760,**opts)
        src=root/'geometry'/key
        if not (src/'sweep.json').exists():save(src/'sweep.json',{})
        save(src/'capture.json',hashlib.sha256(page.read_bytes()).hexdigest())
        dst.parent.mkdir(exist_ok=True,parents=True)
        if not dst.exists():root.rename(dst)
    except Exception as e:print('skip',key,type(e).__name__)
with ThreadPoolExecutor(3) as pool:
    list(pool.map(prepare,reversed(list(read(d/'pages.json').items()))))
