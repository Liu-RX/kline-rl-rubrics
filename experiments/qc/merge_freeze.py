"""Apply only deterministic guards to sealed judgments, without rerolling the model."""
from .merge_run import ROOT,HOME,OUT,read,save
from .visual_delta import charge,digest
from pathlib import Path
from copy import deepcopy
import sys,time

def freeze(k,paired):
    name=k+'.json'
    base=HOME/'p0_150'
    src=ROOT/('paired/ABC' if paired else 'regenerated')/'results'/name
    target=ROOT/'sealed'/('paired' if paired else 'full')/name
    if not src.exists():return False
    d=read(base/read(base/'official.json')[k]['result'] if paired else OUT/'reviewed/results'/name)
    r=read(src)
    base_rows={a['id']:a for a in d['ledger'] if a['points']}
    if 'v28Spec' in r:d['v28Spec']=r['v28Spec']
    for s,info in r['visualDelta'].items():
        checks=info['checks']
        props=[dict(ref=c['ref'],rule=list(d['rules']).index(c['hint']['owner'])+1) for c in checks if c['value']<1]
        d=charge(d,checks,info['groups'],props,info['folder'],s)
        d['visualDelta'][s]=info
    assert d['cap']==r['cap'] and d['confirmed']==r['confirmed']
    for a in d['ledger']:
        if a['id'] in base_rows:
            assert a['points']>0 and base_rows[a['id']]['why'] in a['why']
    save(target,d)
    return True

if __name__=='__main__':
    for k in read(ROOT/'split.json')['sealed50']:assert freeze(k,True)
    pending=set(read(OUT/'pages.json'))
    while pending:
        pending={k for k in pending if not freeze(k,False)}
        if pending:
            if (OUT/'closed').exists():raise ValueError(pending)
            time.sleep(4)
    for g in ('paired','full'):
        save(ROOT/'sealed'/(g+'.json'),{f.stem:digest(read(f)) for f in (ROOT/'sealed'/g).glob('*.json')})
