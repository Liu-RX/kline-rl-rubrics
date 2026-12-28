"""Re-evaluate deliveries whose earlier archive index contained non-delivery siblings."""
from .merge_run import ROOT,OUT,read,save,load,run,ThreadPoolExecutor,os,shutil
import sys,time
TARGET=ROOT/'clean'
def setup():
    changed={}
    for k,p in read(OUT/'pages.json').items():
        w=load(p)
        if w.digest==p['fingerprint']:continue
        changed[k]=dict(p,fingerprint=w.digest)
        src=OUT/'visual/browser'/k/'geometry'/k
        dst=TARGET/'visual/browser'/k/'geometry'/k
        if not dst.exists():shutil.copytree(src,dst)
        for arm in ['B','C']:
            dst=TARGET/'supplemental'/arm/k
            if not dst.exists():shutil.copytree(OUT/'supplemental'/arm/k,dst)
    for key in ('rules','queries'):
        if not (TARGET/key).exists():(TARGET/key).symlink_to(OUT/key)
    save(TARGET/'pages.json',changed);save(TARGET/'inputs.json',{k:p['path'] for k,p in changed.items()})
    for name in ('judging','inspecting','reviewing'):(TARGET/name).touch()
    print(len(changed))
def main(mode):
    from . import merge_run
    if mode=='setup':return setup()
    merge_run.OUT=TARGET
    merge_run.ROOT=TARGET
    if mode=='complete':return merge_run.complete()
    merge_run.main(mode)
    flag={'agent':'judging','visual':'inspecting','final':'reviewing'}.get(mode)
    if flag:(TARGET/flag).unlink(missing_ok=True)

def seal():
    from . import p0_batch_report as audit
    from .merge_match import paid
    from .visual_delta import digest
    run.OUT=audit.OUT=TARGET/'independent'
    run.configure()
    refs={p['k']:p['labels'] for p in read(ROOT.parent/'p0_150/report.json')['pages']}
    def one(k):
        f=k+'.json'
        src=TARGET/'regenerated/results'/f
        while not src.exists():time.sleep(5)
        before=read(TARGET/'reviewed/results'/f)
        after=read(src)
        assert before['confirmed']==after['confirmed'] and before['cap']==after['cap']
        save(audit.OUT/'seal'/f,dict(before=digest(before),after=digest(after)))
        if k in refs:
            pairs=audit.align(k,refs[k],paid(before),paid(after))
            save(audit.OUT/'matches'/f,pairs)
    with ThreadPoolExecutor(22) as pool:list(pool.map(one,read(TARGET/'pages.json')))
if __name__=='__main__':seal() if sys.argv[1]=='seal' else main(sys.argv[1])
