"""Label-free paired replay from frozen evidence and query-specific atomic rules."""
from .merge_run import ROOT,OUT,read,save,run,ThreadPoolExecutor
from .general import review_overlay
from .delivery import contextual
import sys
DEST=ROOT.parent/'general_p0'
def source(k):
    return ROOT/'clean' if k in read(ROOT/'clean/pages.json') else OUT
def baseline(k):
    return read(ROOT/read(ROOT/'release.json')[k]['ledger'])
def one(k,mode):
    run.api.worker.key,run.api.worker.seq=k,0
    dest=DEST/mode/'results'/(k+'.json')
    if dest.exists():return
    src=source(k)
    p=read(src/'pages.json')[k]
    d=baseline(k)
    folder=src/'final/impact'/k
    ask=contextual(run.api.ask,p)
    if mode.startswith('overlay'):
        r=review_overlay(ask,folder,d['impact'])
    elif mode in ('trial','all'):
        r=judge(d,ask,k,p,src,folder,mode)
    else:raise ValueError(mode)
    if r:
        save(dest,r)
        print(k,r.get('level'),r.get('score'),flush=True)
def judge(d,ask,k,p,src,folder,mode):
    from .general import retry,verify_impact,visual_finding
    from .impact import measured_overlay
    from kline.scoring.formal_reward import score_impact,review_supplement,extend_visual
    from copy import deepcopy
    from kline.generation.kline_qc_coverage import resolve_plan
    from .merge_live import prepare
    import shutil
    work=DEST/mode
    name=k+'.json'
    # Reuse primary observations only. Never submit old decisions or labels.
    base=dict(d['preReview'],rules=d['rules'],objectiveTerms=d['objectiveTerms'],visualWeight=d['visualWeight'])
    impact=deepcopy(d['impact'])
    impact['findings']=[a for a in impact['findings'] if a['code']!='overlay']
    measurement=impact['coverage'].get('overlayMeasurement',{})
    if measurement.get('baseline'):
        hit=measured_overlay(impact['hover'],measurement)
        if hit:impact['findings'].append(hit)
    rule=read(OUT/'rules'/name)['reward']
    rows=read(src/'initial'/name)['rows'][len(base['objective']):]
    cached=work/'base'/name
    if not cached.exists():
        f=DEST/'overlay3/results'/name
        if mode=='trial' and f.exists():
            impact['overlayReview']=read(f)
            item=visual_finding(impact['overlayReview'])
            if item:impact['findings'].append(item)
        else:impact=verify_impact(ask,folder,impact)
        b=retry(lambda:score_impact(deepcopy(base),impact,p['path'],p['query'],folder,ask,rule['atoms'],rows,
                      src/'visual/supplement'/k,src/'runs'/k,True,False))
        save(cached,b)
    b=read(cached)
    aux=work/'supplemental'
    for arm in ('B','C','control'):
        orig=src/'supplemental'/arm/k
        target=aux/arm/k
        if orig.exists() and not target.exists():shutil.copytree(orig,target)
    spec=deepcopy(d['v28Spec'])
    assert spec['plan']==resolve_plan(rule)
    new=work/'proof'/k
    for arm in 'AB':
        if not (new/arm).exists():shutil.copytree(Path(spec['path'])/arm,new/arm)
    spec['path']=str(new)
    b['v28Spec']=spec
    # Keep the extra full-frame control as a separately measurable final stage.
    def first_pass():
        reviewed=review_supplement(b,p['path'],p['query'],aux,k,ask)
        return extend_visual(reviewed,ask,p['query'],aux,k)
    return retry(first_pass)

from pathlib import Path
def main(mode,keys):
    import os
    os.environ.setdefault("QC_REQUEST_TIMEOUT","100")
    run.OUT=DEST/mode
    run.configure()
    with ThreadPoolExecutor(22) as pool:list(pool.map(lambda k:one(k,mode),keys or read(OUT/'pages.json')))
if __name__=='__main__':main(sys.argv[1],sys.argv[2:])
