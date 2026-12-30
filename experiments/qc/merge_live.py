"""Optional V28 evidence extension shared by standalone and archive judges."""
import os,hashlib,time
from pathlib import Path
from kline.scoring.atomic import save,read
from .visual_delta import ranges,adjudicate,apply,digest

def mode():
    value=os.getenv('KLINE_V28','')
    if value not in ('','A','AB','ABC'):raise ValueError('KLINE_V28 must be A, AB, ABC or unset')
    return value

def version():
    root=Path(__file__).resolve().parent
    return digest([hashlib.sha256(f.read_bytes()).hexdigest() for f in [
        *(root/n for n in ('merge_live.py','general.py','paint.js','range_evidence.py','drawing_evidence.py','directed.py','visual_delta.py','root_review.py','impact_controls.py')),
        *(root.parents[1]/n for n in (
            'kline/scoring/visual_pass.py',
            'kline/scoring/kline_qc_evidence.py',
            'kline/generation/kline_qc_coverage.py'))]])

def prepare(folder,page,query,plan,stage,context=''):
    from .range_evidence import capture_ranges
    from .drawing_evidence import capture
    token=digest([version(),query,hashlib.sha256(Path(page).read_bytes()).hexdigest(),context,plan,[1440,900]])
    base=Path(folder)/token
    for s,fn,file in [('A',capture_ranges,'ranges.json'),('B',capture,'observations.json')]:
        if s not in stage:continue
        if not (base/s/file).exists():fn(page,base/s)
    return dict(path=str(base),plan=plan,stage=stage,token=token)

def augment(d,ask,query,p0,model):
    from .directed import collect
    if not d.get('v28Spec'):return d
    spec=d['v28Spec']
    base=Path(spec['path'])
    sources={s:base/s for s in 'AB'}
    for s in spec['stage']:
        if s in d.get('visualDelta',{}):continue
        start=time.monotonic()
        if s=='C':
            src=base/'C'/digest([d['visualDelta'],[(p.name,hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(p0.glob('*.jpg'))]])
            hints=collect(d,sources,p0,src)['hints']
        else:
            src=sources[s]
            hints=ranges(src) if s=='A' else read(src/'observations.json')['hints']
        token=digest([version(),s,model,query,d['ledger'],d['rules'],hints,
            [hashlib.sha256((src/(h[t]+'.jpg')).read_bytes()).hexdigest() for h in hints for t in ('shot','hover') if t in h]])
        folder=base/'checks'/token
        dest=folder/'delta.json'
        if dest.exists():
            cached=read(dest)
            d['ledger']=cached['ledger']
            d.setdefault('visualDelta',{})[s]=cached['delta']
            from kline.scoring.formal_reward import reprice
            d=reprice(d)
            continue
        for trial in range(3):
            try:
                report=adjudicate(ask,query,src,folder,hints)
                out=apply(ask,query,d,report,folder,s)
                break
            except Exception:
                if trial==2:raise
        d=out
        delta=d['visualDelta'][s]
        delta.update(seconds=time.monotonic()-start,retries=trial)
        save(dest,dict(ledger=d['ledger'],delta=delta))
    return d
