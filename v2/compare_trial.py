"""Recompute like-for-like totals. Keep historical and counterfactual panels apart."""
from .trial import BASE,SAMPLE,load,save
from .gateway import ROOT
from .trial_report import metrics
from itertools import combinations
from statistics import mean

STAGES=dict(standalone='V1 独立',published='V1 复审',final='V2 原共同项',forced='仅强制终审',matched='校准取证与精度',scored='再加窄屏 · 终版',v1='盲测 V1 规则',v2='盲测 V2 规则')


def read(c,stage):
    k=c['id']+'.json'
    if stage in ('standalone','published'):
        old=load(ROOT/'evaluation/agent'/stage/k)
        spec=load(ROOT/'evaluation/p0/spec'/(c['query_id']+'.json'))
        terms=spec['objective']+spec['subjective']
        assert old.get('terms',terms)==terms and old.get('rules',spec)==spec and len(terms)==len(old['rows'])
        return dict(rows=[dict(id=j,kind='visual' if j>=len(spec['objective']) else 'read',score=r[0]) for j,r in enumerate(old['rows'])])
    if stage in ('v1','v2'):
        return dict(rows=[dict(id=j,kind='visual' if r['visual'] else 'read',score=r['score'])
                          for j,r in enumerate(load(BASE/'blind'/k)[stage])])
    return load(BASE/stage/k)


def compare(cases):
    result={}
    for stage,name in STAGES.items():
        records=[(c['query_id'],read(c,stage)) for c in cases]
        d=dict(name=name,obj=metrics(records,True),all=metrics(records,False),queries={})
        for q in SAMPLE:
            group=[(k,r) for k,r in records if k==q]
            cols=[col for col in zip(*(r['rows'] for _,r in group)) if all(i['score'] is not None for i in col)]
            scores=[mean(i['score'] for i in row) for row in zip(*cols)]
            d['queries'][q]=dict(all=metrics(group,False),obj=metrics(group,True),scores=scores,
                gap=mean(abs(x-y) for x,y in combinations(scores,2)))
        d['gap']=mean(x['gap'] for x in d['queries'].values())
        result[stage]=d
        print(stage,d['obj']['different'],d['all']['different'],round(100*d['gap'],2),[(r['obj']['different'],r['all']['different'],r['all']['common'],[round(100*s,1) for s in r['scores']]) for r in d['queries'].values()])
    save(BASE/'comparison.json',result)
    return result


if __name__=='__main__':
    compare(load(BASE/'cases.json'))
