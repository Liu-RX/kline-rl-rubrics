"""Use exact half-points to compare ties, and blind references to assess direction."""
from collections import Counter
from itertools import combinations
from statistics import mean,median
from .experiment import OUT,ROOT,QUESTIONS,load,write

ARMS='ABCDE'
TITLES=['V1 独立自查','Rollcraft 自主取证','增加金融复算','增加交互覆盖要求','增加五维核验说明']
def anchors():
    result={}
    for group in ('us','cn','visual'):
        path=OUT/f'audit_{group}.json'
        if not path.exists():continue
        for row in load(path):
            key=(row['key'],row['id'])
            assert key not in result
            result[key]=dict(row,visual=group=='visual')
    return result


def read(arm,k):
    q=k.split('__')[0]
    if arm=='A':
        d=load(ROOT/'evaluation/agent/standalone'/f'{k}.json')
        return dict(rows=[dict(id=n+1,score=row[0],why=row[1]) for n,row in enumerate(d['rows'])])
    attempts=sorted((OUT/'verified'/arm/k).glob('*/audit.json'))
    audits=[load(p) for p in attempts]
    for path,audit in zip(attempts,audits):
        if 'invalid' in audit:continue
        d=load(path.with_name('result.json'))
        d['rows'].sort(key=lambda r:r['id'])
        if arm=='E':assert load(OUT/'expert'/f'{q}.json')['v1_ids']==list(range(1,len(d['rows'])+1))
        return dict(d,audit=audit,attempts=audits)


def pair_stats(records,items):
    vals=[sum(r['score'] for r in d['rows'][:items]) for d in records]
    diffs=[abs(x-y) for x,y in combinations(vals,2)]
    return dict(pairs=len(diffs),different=sum(x>0 for x in diffs),gap=mean(diffs)/items if diffs else None,
                width=(max(vals)-min(vals))/items if vals else None)


def results():
    refs=anchors()
    allruns={a:{} for a in ARMS}
    for arm in ARMS:
        for q in QUESTIONS:
            for n in range(1,6):
                key=f'{q}__r{n:02d}'
                d=read(arm,key)
                if not d:continue
                d['score']=mean(r['score'] for r in d['rows'])
                allruns[arm][key]=d
    return allruns,refs


def summary(records,refs):
    groups={}
    cnt=Counter()
    mistakes=[]
    for q in QUESTIONS:
        v1=load(ROOT/'evaluation/p0/spec'/f'{q}.json')
        runs=[r for k,r in records.items() if k.startswith(q+'__')]
        if not runs:continue
        n=len(v1['objective'])
        count=n+len(v1['subjective'])
        assert all(len(d['rows'])==count for d in runs)
        groups[q]=dict(all=pair_stats(runs,count),obj=pair_stats(runs,n),
                       varying=sum(len(set(r['score'] for r in col))>1 for col in zip(*(d['rows'] for d in runs))))
        for d in runs:
            scores=[r['score'] for r in d['rows']]
            cnt.update(cells=count,zero=scores.count(0),half=scores.count(.5),perfect=int(min(scores)==1))
    for (key,i),ref in refs.items():
        if key not in records:continue
        r=records[key]['rows'][i-1]
        assert r['id']==i
        ok=r['score']==ref['score']
        if not ok:mistakes.append([key,i])
        if ref['visual']:cnt.update(vis=1,vok=int(ok))
        else:
            cnt.update(obj=1,ok=int(ok))
            if ref['score']==0:cnt.update(bad=1,hit=int(ok))
            else:cnt.update(good=1,fp=int(not ok))
    costs=[d['audit'] for d in records.values() if 'audit' in d]
    attempts=[a for d in records.values() for a in d.get('attempts',[])]
    if costs:
        cnt.update(requests=sum(a['requests'] for a in attempts),tokens=sum(a['total_tokens'] for a in attempts),
                   seconds=sum(a['seconds'] for a in attempts),median=median(a['seconds'] for a in costs),
                   metadata=sum(len(a.get('metadata_fixes',[])) for a in costs),
                   paths=sum(a['paths'] for a in costs),low=sum(a['low'] for a in costs),
                   unread=sum(len(a['unread']) for a in costs),attempts=len(attempts))
        for k in ('financial','native','browser_cli','playwright'):cnt[k]=sum(a[k] for a in costs)
    cnt.update(n=len(records),different=sum(g['all']['different'] for g in groups.values()),
               objective_pairs=sum(g['obj']['different'] for g in groups.values()),pairs=sum(g['all']['pairs'] for g in groups.values()),
               varying=sum(g['varying'] for g in groups.values()))
    if records:cnt.update(avg=mean(d['score'] for d in records.values()))
    if cnt['pairs']:cnt.update(gap=sum((g['all']['gap'] or 0)*g['all']['pairs'] for g in groups.values())/cnt['pairs'])
    return dict(cnt,queries=groups,errors=mistakes)


def compare(runs,refs):
    table={}
    for arm,data in runs.items():
        s=summary(data,refs)
        if not s['n']:continue
        print(arm,*(f'{k}={s.get(k)}' for k in 'n different pairs objective_pairs varying hit bad fp good vok vis median low unread financial'.split()))
        table[arm]=s
    return table


if __name__=='__main__':
    table=compare(*results())
    write(OUT/'metrics.json',table)
