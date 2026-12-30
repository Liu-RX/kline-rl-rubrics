"""Offline paired audit. None stays unknown. No model requests or reward changes."""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import json
from .pangu import OUT,ROOT,save


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def summarize(group):
    total=Counter()
    detail={}
    for q,records in group.items():
        vectors=list(records.values())
        columns=list(zip(*vectors))
        assert all(len(v)==len(columns) for v in vectors)
        common=[i for i,c in enumerate(columns) if None not in c]
        varying=[i for i in common if len(set(columns[i]))>1]
        scores=[sum(v[i] for i in common) for v in vectors]
        counts=Counter(queries=1,cases=len(vectors),rules=len(columns),common=len(common),
                       varied=len(varying),all_pass=sum(set(c)=={1} for c in columns),
                       unresolved_rules=len(columns)-len(common),pairs=0,ties=0)
        for a,b in combinations(vectors,2):
            delta=[x-y for x,y in zip(a,b) if None not in (x,y)]
            if delta:
                counts['pair_shared']+=1
                counts['pair_shared_ties']+=int(sum(delta)==0)
        if common:
            counts['flat_groups']=int(not varying)
            for a,b in combinations(scores,2):
                counts['pairs']+=1
                counts['ties']+=int(a==b)
        for v in vectors:
            misses=sum(x in (0,.5) for x in v)
            counts.update(items=len(v),zeros=v.count(0),halves=v.count(.5),unknown=v.count(None),
                          no_deduction=int(not misses),one_deduction=int(misses==1),
                          full=int(set(v)=={1}),complete=int(None not in v))
        detail[q]=dict(counts)
        total.update(counts)
    return dict(total=dict(total),detail=detail)


def main():
    old={q['id']:q for q in read(ROOT/'examples/debug_set.json')}
    stages=Counter()
    groups={k:defaultdict(dict) for k in ['standalone','published','paired','all']}
    numeric={k:defaultdict(dict) for k in groups}
    types=Counter()
    visual=Counter()
    for q in old:
        v=read(OUT/'rules'/(q+'.json'))
        assert v['query']==old[q]['query']
        for stage in ['drafts/gemini-3.8-flash','audited','rules']:
            stages[stage]+=len(read(OUT/stage/(q+'.json'))['items'])
        for stage in ['atomic/rules','p0/spec']:
            spec=read(ROOT/'evaluation'/stage/(q+'.json'))
            stages[stage]+=len(spec['objective'])+len(spec['subjective'])
            visual[stage]+=len(spec['subjective'])
        visual['rules']+=sum(r['kind']=='visual' for r in v['items'])
    for c in read(OUT/'cases.json'):
        k,q=c['id'],c['query_id']
        report=read(OUT/'checked'/(k+'.json'))
        assert report['version']==read(OUT/'rules'/(q+'.json'))['version']
        groups['all'][q][k]=[r['score'] for r in report['rows']]
        numeric['all'][q][k]=[r['score'] for r in report['rows'] if r['kind']!='visual']
        if q not in old:
            continue
        assert c['pages']==next(r['pages'] for r in old[q]['runs'] if r['run_id']==k)
        groups['paired'][q][k]=groups['all'][q][k]
        numeric['paired'][q][k]=numeric['all'][q][k]
        base=read(ROOT/'evaluation/p0/spec'/(q+'.json'))
        for stage in ['standalone','published']:
            a=read(ROOT/'evaluation/agent'/stage/(k+'.json'))
            groups[stage][q][k]=[r[0] for r in a['rows']]
            assert len(a['rows'])==len(base['objective'])+len(base['subjective'])
            numeric[stage][q][k]=groups[stage][q][k][:len(base['objective'])]
        for r in report['rows']:
            types[r['kind']+'_'+str(r['score'])]+=1
    results={k:summarize(g) for k,g in groups.items()}
    objective={k:summarize(g) for k,g in numeric.items()}
    for k,v in objective.items():
        print(k,'objective',v['total'])
    save(OUT/'discrimination.json',dict(objective=objective,stages=stages,visual=visual,paired_types=types,**results))
    print(stages,visual,types)
    for k,v in results.items():
        print(k,v['total'])
    for q in old:
        print(q,*[tuple(v['detail'][q][x] for x in ['rules','common','varied','ties']) for v in list(results.values())[:3]])


if __name__=='__main__':
    main()
