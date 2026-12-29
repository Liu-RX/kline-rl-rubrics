"""Paired final charges only. References and reviews are never supplied to the judges."""
from .next100 import D,CONFIG,read,save
from .merge_report import csvout
from .merge_match import digest,paid
from .quality_scores import causes,scores
from pathlib import Path
from urllib.parse import quote
from statistics import median,mean
from collections import Counter
import json,random,sys

def calls(arm):
    records=[]
    for path in (D/arm).glob('**/calls/*.json'):
        item=read(path)
        if 'model' not in item:continue
        assert (item['model'],item.get('effort'))==CONFIG[arm][:2],path
        usage=item.get('usage') or {}
        records.append(dict(arm=arm,key=path.parent.parent.name,stage=path.relative_to(D/arm).parts[0],
            seconds=round(item['seconds'],3),completion=usage.get('completion_tokens',0),prompt=usage.get('prompt_tokens',0)))
    return records

def paired(xs,field='hit'):
    def value(x,arm):
        return bool(x[arm]) if field=='hit' else x[arm+'level'] in ('S0','S1')
    out=dict(n=len(xs),A=sum(value(x,'A') for x in xs),B=sum(value(x,'B') for x in xs),
             both=sum(value(x,'A') and value(x,'B') for x in xs))
    if not xs:return out
    by={}
    for x in xs:
        entry=by.setdefault(x['key'],[0,0])
        entry[0]+=value(x,'B')-value(x,'A');entry[1]+=1
    pop=list(by.values())
    rng=random.Random(128)
    ds=[]
    for i in range(3000):
        a,b=zip(*rng.choices(pop,k=len(pop)))
        ds.append(round(100*sum(a)/sum(b),2))
    out['diff95']=[sorted(ds)[j] for j in (75,2924)]
    return out

def report():
    pages=read(D/'pages.json')
    inputs=read(D/'audit_inputs.json')
    gold=read(D/'gold.json')
    refs=read(D/'refs.json')
    manual={}
    for p in sorted(D.glob('charge_review*.json')):
        for k,v in read(p).items():
            for arm,claims in v.items():
                for idx,item in claims.items():manual[k,arm,idx]=item
    overrides={}
    for p in sorted(D.glob('align_review*.json')):
        for r in read(p):overrides[r['key'],int(r['num'])]=r
    checks=[];issues=[];products=[];cards=[]
    failed=read(D/'failures.json') if (D/'failures.json').exists() else {}
    excluded=[]
    assert len(pages)==100 and set(failed)<=set(pages)
    for k,p in pages.items():
        if k in failed:
            f=failed[k]
            assert not (D/f['arm']/'reviewed/results'/(k+'.json')).exists()
            row=dict(key=k,reason=f['reason'],arm=f['arm'],title=p['query'],product=quote(str(Path(p['path']).relative_to(D))),scores={})
            for a in CONFIG:
                other=D/a/'reviewed/results'/(k+'.json')
                if other.exists():
                    assert digest(read(other))==read(D/a/'seal'/other.name)
                    row['scores'][a]=scores(read(other))['cap']
            excluded.append(row)
            continue
        name=k+'.json'
        details={};levels={};row=dict(key=k,scope=inputs[k]['scope'],group=gold[k]['kind'],title=p['query'])
        for arm in CONFIG:
            raw=read(D/arm/'reviewed/results'/name)
            assert digest(raw)==read(D/arm/'seal'/name)
            assert not raw['impact'].get('error') and set(raw['visualDelta'])==set('ABC')
            assert read(D/arm/'runs'/k/'decision.json')['model']==CONFIG[arm][0]
            grades={idx:level for idx,level,w in causes(raw)}
            levels[arm]=grades
            review={x[0]:x[1:] for x in read(D/'checks'/arm/'result'/name)}
            assert set(review)==set(grades)
            score=scores(raw)
            for col in ('cap','raw','S0','S1','S2'):row[arm+col]=score[col]
            details[arm]=[]
            for idx,why in paid(raw).items():
                independent=manual.get((k,arm,idx))
                status,grade,comment=independent or review[idx]
                assert status in ('yes','no','unknown')
                record=dict(key=k,arm=arm,id=idx,level=grades[idx],claim=why,status=status,grade=grade,
                            reviewer='independent' if independent else 'flash',why=comment)
                checks.append(record);details[arm].append(record)
        products.append(row)
        hits=read(D/'checks/pair/result'/name)
        assert len(hits)==len(refs[k])
        entries=[]
        for i,(x,h) in enumerate(zip(refs[k],hits),1):
            changed=overrides.get((k,i),{})
            item=dict(key=k,num=i,group=x['group'],serious=x['serious'],issue=x['issue'],correction=changed.get('why',''))
            for arm in CONFIG:
                m=changed.get(arm,h[arm])
                assert not m or m in levels[arm]
                item.update({arm:m,arm+'level':levels[arm].get(m,''),arm+'auto':h[arm]})
            entries.append(item);issues.append(item)
        cards.append(dict(**row,product=quote(str(Path(p['path']).relative_to(D))),claims=details,issues=entries))
    assert len(cards)+len(excluded)==100
    clear=[x for x in issues if x['group']=='明确']
    strong=[x for x in issues if x['serious']]
    stats=dict(excluded=excluded,paired=len(cards),clear=paired(clear),raw=paired([x for x in issues if x['group']!='补查']),
               serious=paired(strong),graded=paired(strong,'grade'),
               humanSevere=paired([x for x in strong if x['group']=='明确']),
               extraSevere=paired([x for x in strong if x['group']=='补查']))
    stats['scope']={}
    for scope in ('workspace','html'):
        subset=[p for p in products if p['scope']==scope]
        keys={p['key'] for p in subset}
        stats['scope'][scope]=dict(n=len(keys),passed=sum(p['group']=='pass' for p in subset),
            clear=paired([x for x in clear if x['key'] in keys]),
            serious=paired([x for x in strong if x['key'] in keys]))
    records=[]
    for arm in CONFIG:
        cs=[x for x in checks if x['arm']==arm]
        major=[x for x in cs if x['level']!='S2']
        control={p['key'] for p in products if p['group']=='pass'}
        good=[p[arm+'cap'] for p in products if p['group']=='pass']
        bad=[p[arm+'cap'] for p in products if p['group']=='fail']
        freq=Counter(good+bad)
        cost=[c for c in calls(arm) if c["key"] not in failed];records+=cost
        stats[arm]=dict(mean=mean(good+bad),meanPass=mean(good),meanFail=mean(bad),
            unique=len(freq),tied=sum(v*(v-1)//2 for v in freq.values()),
            rank=sum((a>b)+.5*(a==b) for a in good for b in bad)/(len(good)*len(bad)),
            all=Counter(x['status'] for x in cs),severe=Counter(x['status'] for x in major),
            confirmedMajor=sum(x['status']=='yes' and x['grade'] in ('S0','S1') for x in major),
            independentMajor=sum(x['reviewer']=='independent' for x in major),
            passFalsePages=len({x['key'] for x in cs if x['key'] in control and x['status']=='no'}),
            passFalseCharges=sum(x['key'] in control and x['status']=='no' for x in cs),
            calls=len(cost),completion=sum(x['completion'] for x in cost),prompt=sum(x['prompt'] for x in cost),
            requestSeconds=round(sum(x['seconds'] for x in cost)),medianSeconds=median(x['seconds'] for x in cost))
    for name,items in [('scores',products),('issues',issues),('checks',checks),('cost',records)]:
        csvout(D/(name+'.csv'),items)
    save(D/'stats.json',stats)
    print(stats)
    tpl=Path(__file__).with_name('next100.html').read_text()
    (D/'index.html').write_text(tpl.replace('__STATS__',json.dumps(stats).replace('<',r'\u003c')).replace('__CARDS__',json.dumps(cards,ensure_ascii=False).replace('<',r'\u003c')))
if __name__=='__main__':report()
