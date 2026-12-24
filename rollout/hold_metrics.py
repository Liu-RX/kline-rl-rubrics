"""Read-only report. Human/independent review labels never enter a scoring input."""
from itertools import combinations
from statistics import mean,median
from .holdout import QS,HOME,ROOT,load,write
from .metrics import pair_stats

def primary(arm,key):
    folder=HOME/'verified'/arm/key
    attempts=sorted(folder.glob('*/audit.json'))
    audits=[load(p) for p in attempts]
    for path,a in zip(attempts,audits):
        if 'invalid' in a:continue
        report=load(path.with_name('result.json'))
        report['rows'].sort(key=lambda r:r['id'])
        return dict(report,audit=a,attempts=audits)
    raise ValueError(f'incomplete {arm} {key}')

def measures(data,refs):
    scores=[v['score'] for v in data.values()]
    diffs=[]
    objective=[]
    for q in QS:
        n=len(load(ROOT/'evaluation/p0/spec'/f'{q}.json')['objective'])
        items=[d for k,d in data.items() if k.startswith(q+'__')]
        diffs.extend(abs(a['score']-b['score']) for a,b in combinations(items,2))
        objective.append(pair_stats(items,n)['different'])
    checks={'bad':0,'hit':0,'good':0,'fp':0,'visual':0,'agree':0}
    for key,rows in refs.items():
        for i,r in rows.items():
            match=data[key]['rows'][int(i)-1]['score']==r['score']
            if r['visual']:
                checks['visual']+=1
                checks['agree']+=match
            elif r['score']==0:
                checks['bad']+=1
                checks['hit']+=match
            else:
                checks['good']+=1
                checks['fp']+=not match
    return dict(avg=mean(scores),perfect=scores.count(1),different=sum(v>0 for v in diffs),gap=mean(diffs),
                objective=sum(objective),**checks)

def repeat(runs):
    rows={}
    diffs=[]
    totals=[0,0]
    equal=[0,0]
    for key in runs['R']:
        copies=[runs[a][key] for a in 'BRS']
        delta=[abs(x['score']-y['score']) for x,y in combinations(copies,2)]
        diffs.extend(delta)
        criteria=load(HOME/'B'/key/'criteria.json')['items']
        changes=[]
        for item,col in zip(criteria,zip(*(d['rows'] for d in copies))):
            values=[x['score'] for x in col]
            j=int(item['visual'])
            totals[j]+=1
            equal[j]+=len(set(values))==1
            if len(set(values))>1:changes.append(item['id'])
        rows[key]=dict(scores=[d['score'] for d in copies],changed=changes,span=max(delta),gap=mean(delta))
    ordering={}
    for q in QS:
        signs=[]
        for a in 'BRS':
            diff=runs[a][q+'__r01']['score']-runs[a][q+'__r02']['score']
            signs.append((diff>0)-(diff<0))
        ordering[q]=signs
    return dict(rows=rows,total=totals,equal=equal,mean_gap=mean(diffs),max_gap=max(diffs),
                stable=sum(v['span']==0 for v in rows.values()),ordering=ordering,
                flips=sum(-1 in v and 1 in v for v in ordering.values()))

def read_all():
    allruns={a:{} for a in 'BRS'}
    base={a:{} for a in 'BRS'}
    stages={s:{} for s in 'AFGH'}
    refs={}
    for arm in 'BRS':
        for d in sorted((HOME/arm).glob('k*')):
            key=d.name
            source=HOME/'reviews'/arm/'recovery'/key
            raw=primary(arm,key)
            items=load(d/'criteria.json')['items']
            for suffix in ('criteria.json','hashes.json','spec.json'):
                assert load(d/suffix)==load(HOME/'B'/key/suffix)
            raw['score']=mean(x['score'] for x in raw['rows'])
            base[arm][key]=raw
            final=load(source/'I.json')
            assert [x['id'] for x in final['rows']]==[x['id'] for x in items]
            assert all(x['score'] in ([0,.5,1] if i['visual'] else [0,1]) for i,x in zip(items,final['rows']))
            assert final['score']==mean(x['score'] for x in final['rows'])
            allruns[arm][key]=final
            if arm!='B':continue
            old=load(ROOT/'evaluation/agent/standalone'/f'{key}.json')
            assert old['terms']==[i['statement'] for i in items]
            stages['A'][key]=dict(rows=[dict(id=n,score=r[0],why=r[1]) for n,r in enumerate(old['rows'],1)],score=mean(r[0] for r in old['rows']))
            for s in 'FGH':stages[s][key]=load(source/(s+'.json'))
    assert list(map(len,allruns.values()))==[40,16,16]
    for path in HOME.glob('blind_*.json'):
        for r in load(path):
            k,i=r['key'],r['id']
            item=load(HOME/'B'/k/'criteria.json')['items'][i-1]
            assert item['id']==i and str(i) not in refs.setdefault(k,{})
            assert r['score'] in ([0,.5,1] if item['visual'] else [0,1])
            refs[k][str(i)]=dict(r,visual=item['visual'])
    stages.update(B=base['B'],I=allruns['B'])
    costs=[]
    for arm,d in base.items():
        for k,v in d.items():
            reviews=HOME/'reviews'/arm/'recovery'/k
            meta=[load(reviews/f'{name}.json')['meta'] for name in ('review','confirmed','paint','surface','ui')
                  if (reviews/f'{name}.json').exists() and 'meta' in load(reviews/f'{name}.json')]
            costs.append(dict(arm=arm,key=k,tries=len(v['attempts']),seconds=v['audit']['seconds'],
              requests=sum(a['requests'] for a in v['attempts']),tokens=sum(a['total_tokens'] for a in v['attempts']),
              review_calls=len(meta),review_tokens=sum((m.get('usage') or {}).get('total_tokens',0) for m in meta)))
    metrics=dict(stages={s:measures(stages[s],refs) for s in 'ABFGHI'},primary=repeat(base),final=repeat(allruns),
                 attempts=sum(c['tries'] for c in costs),cost=costs)
    return metrics,refs,stages,base,allruns

if __name__=='__main__':
    metrics,*_=read_all()
    write(HOME/'metrics.json',metrics)
