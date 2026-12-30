"""Build the policy comparison directly from signed-off paired judgments."""
import csv,json,random
from collections import Counter
from pathlib import Path
from statistics import mean,median
from urllib.parse import quote
from .next100_report import D,read,digest,csvout,save
from kline.scoring.formal_reward import reprice
from kline.scoring.reward_schemes import FIXED,causes


def load_rows(name):
    with (D/name).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def metrics(rows,m,policy):
    values=[r[m+policy] for r in rows]
    c=Counter(values)
    good,bad=([r[m+policy] for r in rows if r['group']==g] for g in ('pass','fail'))
    rank=mean((x>y)+.5*(x==y) for x in good for y in bad)
    return dict(mean=mean(values),median=median(values),unique=len(c),freq=c.most_common(),
                ties=sum(n*(n-1)//2 for n in c.values()),good=mean(good),bad=mean(bad),auc=rank,
                min=min(values),max=max(values))


def paired_gain(rows,model):
    """Stratified paired bootstrap on pages. Reuse the same indices for A and B."""
    good,bad=([r for r in rows if r['group']==g] for g in ('pass','fail'))
    def win(x,y):
        return (x>y)+.5*(x==y)
    delta=[[win(g[model+'B'],b[model+'B'])-win(g[model+'A'],b[model+'A'])
            for b in bad] for g in good]
    rng=random.Random(128)
    values=[]
    for _ in range(3000):
        selected=rng.choices(delta,k=len(good))
        ids=rng.choices(range(len(bad)),k=len(bad))
        values.append(sum(row[j] for row in selected for j in ids)/(len(good)*len(bad)))
    values.sort()
    return [values[75],values[2924]]


def compare():
    pages=read(D/'pages.json')
    issues=load_rows('issues.csv')
    checks=load_rows('checks.csv')
    rows=[]
    for p in load_rows('scores.csv'):
        k=p['key']
        row=dict(key=k,group=p['group'],title=p['title'])
        for a,m in [('A','Flash'),('B','Neon')]:
            name=k+'.json'
            doc=read(D/a/'reviewed/results'/name)
            assert digest(doc)==read(D/a/'seal'/name)
            r=reprice(doc,policy='B')
            assert round(r['rewardScores']['A']*100,5)==float(p[a+'cap'])
            assert r['rewardCounts']=={s:int(p[a+s]) for s in FIXED}
            save(D/'repriced'/a/name,r)
            row.update({m+j:round(v*100,5) for j,v in r['rewardScores'].items()})
            row.update({m+j:v for j,v in r['rewardCounts'].items()})
            # Diagnostic only. Leave unknowns and S2 as issued. Do not edit the reward.
            by_id={x['id']:x for x in checks if x['key']==k and x['arm']==a}
            assert set(by_id)==set(r['fixedPenalties'])
            relief=0
            for idx,level,_ in causes(r):
                item=by_id[idx]
                if level=='S2':continue
                assert item['reviewer']=='independent'
                if item['status']=='yes' and item['grade']=='S2':
                    relief+=FIXED[level]-FIXED['S2']
            row[m+'over']=0 if r['gateFailed'] else max(0,100-sum(r['fixedPenalties'].values())+relief)-row[m+'B']
        rows.append(row)
    assert len(rows)==99
    csvout(D/'policies.csv',rows)
    stats={m:{j:metrics(rows,m,j) for j in 'ABCD'} for m in ['Flash','Neon']}
    for m in stats:
        stats[m]['B']['diff95']=paired_gain(rows,m)
        print(m,stats[m]['B']['diff95'])
    save(D/'policy_stats.json',stats)
    for m in stats:
        for j,v in stats[m].items():
            print(m,j,*[round(v[x],4) for x in ('mean','median','min','max','unique','ties','good','bad','auc')])
        print('over',sum(r[m+'over']>0 for r in rows),sum(r[m+'over'] for r in rows))
    for r in rows:
        k=r['key']
        r.update(product=quote(str(Path(pages[k]['path']).relative_to(D))),
                 issues=[x for x in issues if x['key']==k],checks=[x for x in checks if x['key']==k])
    return rows,stats




def misses(rows):
    labels={(r['key'],int(i['num'])):i for r in rows for i in r['issues']
            if i['group']=='明确' and not i['B']}
    details={}
    for n in (1,2,3):
        for review in read(D/f'miss{n}.json'):
            k=review['key'],int(review['num'])
            assert k not in details
            details[k]=review
    result=[]
    for item in read(D/'miss_topics.json'):
        k=item['key'],item['num']
        label=labels.pop(k)
        assert item['issue']==label['issue']
        audit=details.pop(k)
        path=Path(audit['evidence'])
        assert not path.is_absolute() and '..' not in path.parts and (D/path).is_file(),str(path)
        result.append(dict(**item,serious=label['serious']=='True',stage=audit['stage'],
                           reason=audit['reason'],evidence=str(path)))
    assert not labels and not details and len(result)==65
    csvout(D/'misses.csv',result)
    for field in ('stage','topic'):
        print(field,Counter(r[field] for r in result))
    return result


def build(rows,stats):
    missed=misses(rows)
    payload=json.dumps(dict(rows=rows,stats=stats,missed=missed),ensure_ascii=False).replace('<',r'\u003c')
    template=Path(__file__).with_name('next100_rewards.html').read_text()
    (D/'rewards.html').write_text(template.replace('__PAYLOAD__',payload))


if __name__=='__main__':
    build(*compare())
