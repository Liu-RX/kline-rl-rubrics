"""Compile summary and local interactive matrix without exporting raw workspaces."""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
from .trial import BASE,OUT,SAMPLE,load,save,digest


def metrics(reports,objective):
    groups=defaultdict(list)
    counts=Counter()
    for q,report in reports:
        rows=[r for r in report['rows'] if not objective or r['kind']!='visual']
        groups[q].append(rows)
        scores=[r['score'] for r in rows]
        counts.update(items=len(rows),resolved=sum(v is not None for v in scores),
                      zero=scores.count(0),half=scores.count(.5),complete=int(None not in scores))
    for group in groups.values():
        assert all([i['id'] for i in rows]==[i['id'] for i in group[0]] for rows in group)
        common=[col for col in zip(*group) if all(i['score'] is not None for i in col)]
        counts.update(common=len(common),varying=sum(len({i['score'] for i in col})>1 for col in common))
        if common:
            totals=[sum(i['score'] for i in col) for col in zip(*common)]
            for x,y in combinations(totals,2):
                counts.update(pairs=1,different=int(x!=y))
    return dict(counts)


def build(release=False):
    cases=load(BASE/'cases.json')
    data=[]
    groups=defaultdict(list)
    for q in SAMPLE:
        spec=load(BASE/('extended/rules' if release else 'rubrics')/(q+'.json'))
        parent=load(OUT/'rules'/(q+'.json'))
        assert spec['parent']==parent['version']
        runs=[]
        for c in cases:
            if c['query_id']!=q:continue
            key=c['id']
            report=load(BASE/('scored' if release else 'final')/(key+'.json'))
            assert report['version']==spec['version']
            for stage in ['round1','final']:
                value=load(BASE/stage/(key+'.json'))
                groups[stage].append((q,value))
            if c['baseline']:
                groups['before'].append((q,load(OUT/'checked'/(key+'.json'))))
                groups['paired'].append((q,report))
            reviews=[]
            for stage in ['initial','challenge']:
                path=BASE/stage/key
                trace=load(path/'trace.json')
                reviews.append(dict(rows={r['id']:r for r in load(path/'decision.json')['rows']},
                   calls=[dict(tool=e['call']['tool'],image=e.get('result',{}).get('image')) for e in trace['log']],
                   turns=len(trace['history'])))
            runs.append(dict(key=key,report=report,reviews=reviews,prior=c['baseline'],
                             first=(load(BASE/'final'/(key+'.json'))['rows']+[dict(score=None)] if release else load(BASE/'round1'/(key+'.json'))['rows'])))
        data.append(dict(q=q,spec=spec,old=parent,runs=runs))
    summary={k:{'obj':metrics(v,True),'all':metrics(v,False)} for k,v in groups.items()}
    if release:
        from .compare_trial import compare
        summary=compare(cases)
    else:save(BASE/'metrics.json',summary)

    import json
    payload=json.dumps(dict(data=data,stats=summary,release=release),ensure_ascii=False).replace('<','\\u003c')
    template=Path(__file__).with_name('trial.html').read_text()
    (BASE/('results.html' if release else 'index.html')).write_text(template.replace('/*DATA*/',payload))


if __name__=='__main__':
    import sys
    build("--release" in sys.argv)
