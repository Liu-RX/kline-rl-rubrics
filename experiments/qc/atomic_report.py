"""Score replay and offline dashboard. Only this analysis stage loads references."""
from .atomic50 import OUT, OLD, read, save
from kline.generation.rubric_atoms import scores
from collections import Counter
from statistics import mean
import json,os, pathlib
from urllib.parse import quote

def collect():
    pages=read(OLD/'pages.json')
    result=[]
    for x in read(OLD/'board.json'):
        k=x['k']
        page=pages[k]
        p,a=[read(OUT/m/(k+'.json')) for m in ('parent','atoms')]
        assert [{key:z[key] for key in t} for z,t in zip(a,read(OUT/'split'/(k+'.json')))]==read(OUT/'split'/(k+'.json'))
        d=read(OLD/'integrated'/k/'scored.json')
        old=[dict(id='R'+str(i),level=d['levels'][str(i)],group=i,value=r[0],why=r[1])
             for i,r in enumerate(d['objective']+d['rows'],1) if r[0]<1]
        assert os.path.isfile(page['path'])
        variants=[scores(p),scores(a),scores(old,100*d['score'])]
        cap=min([100]+[{'S0':50,'S1':80,'S2':100}[r['level']] for r in d['confirmed']])
        for row,criteria in zip(variants,(p,a,old)):
            row.append(min(row[0],cap))
            # Same grouping and half-credit as 30/12/2, constant 12 per cause.
            row.append(scores([dict(a,level='S1') for a in criteria],0)[2])
        result.append(dict(k=k,q=page['query'],url=quote(os.path.relpath(page['path'],OUT)),
            issues=x['issues'],rows=[p,a,old],confirmed=d['confirmed'],scores=variants))
    assert len(result)==len(pages)==50
    return result

def stats(data):
    for j in range(3):
        for i in range(6):
            bad,other=([x['scores'][j][i] for x in data if bool(x['issues'])==b] for b in (True,False))
            yield [j,i,*[round(t,2) for t in (mean(bad+other),mean(bad),mean(other),mean(other)-mean(bad),
                100*mean((v<w)+.5*(v==w) for v in bad for w in other))],
                sum(v>=90 for v in bad),sum(v<80 for v in other),sum(v==100 for v in bad+other),sum(v==0 for v in bad+other)]

if __name__=='__main__':
    data=collect()
    table=list(stats(data))
    save(OUT/'summary.json',table)
    for row in table:print(row)
    groups=[[r for r in a if r['parent']==p['parent']] for x in data for pp,a,_ in [x['rows']] for p in pp]
    print(len(groups),Counter(map(len,groups)),sum(len(set(a['value'] for a in g))>1 for g in groups))
    for x in data:
        if any(a['level']=='S0' and a['value']<1 for a in x['rows'][1]):print(x['k'],x['scores'][1],[(a['id'],a['group']) for a in x['rows'][1] if a['value']<1])
    template=pathlib.Path(__file__).with_name('atomic_view.html').read_text()
    (OUT/'index.html').write_text(template.replace('/*DATA*/',json.dumps([data,table],ensure_ascii=False).replace('<',r'\u003c')))
