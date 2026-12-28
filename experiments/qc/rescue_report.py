"""Join issue-level review only after the independent recovery runs."""
import json,os
from urllib.parse import quote
from pathlib import Path
from .rescue import DEST,OUT,read,save

def references():
    refs={}
    for x in read(OUT/'report.json')['pages']:
        refs[x['k']]=[dict(why=a['why'],level=a['level'],A=bool(a['match']))
                      for a in x['refs']+x['extra'] if a['level'] in ('S0','S1')]
    for k,code,level,why,paid in read(Path(__file__).with_name('blind50_refs.json'))['targets']:
        old=OUT.parent/'blind50/integrated'/k/'scored.json'
        if not old.exists():continue
        d=read(old)
        codes={a['code'] for a in d['confirmed']}
        hit=bool(paid or code in codes or (code=='math' and codes.intersection({'ma20','repo_days','volume_direction','drawdown'})))
        refs.setdefault(k,[]).append(dict(why=why,level=level,A=hit))
    return refs

def report():
    refs=references()
    audit=read(DEST/'alignment.json')
    data=[]
    for k,p in read(DEST/'pages.json').items():
        x=dict(k=k,q=p['query'],page=quote(os.path.relpath(p['path'],DEST)),targets=refs[k])
        for arm in ('B','B2','C'):
            folder=DEST/arm/k
            d=read(folder/'verdict.json')
            d['pictures']=[str(f.relative_to(DEST)) for f in sorted(folder.glob('*.jpg'))]
            if arm=='C':
                r=read(folder/'run.json')
                d.update(r)
                d['pictures']=[str((folder/(n+'.jpg')).relative_to(DEST)) for n in r['shots'] if n.startswith('S')]
            x[arm]=d
            for i,a in enumerate(x['targets'],1):
                hit=audit[k][arm].get(str(i))
                if hit:assert 1<=hit<=len(d['issues'])
                a[arm]=hit
        data.append(x)
    rows=[a for x in data for a in x['targets']]
    for arms in [('A',),('B',),('B2',),('C',),('A','B'),('A','B2'),('A','C'),('A','B','C'),('A','B','B2','C')]:
        print(arms,sum(any(r[g] for g in arms) for r in rows),len(rows))
    save(DEST/'report.json',data)
    body=Path(__file__).with_name('rescue_view.html').read_text()
    (DEST/'index.html').write_text(body.replace('/*DATA*/',json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')))
if __name__=='__main__':report()
