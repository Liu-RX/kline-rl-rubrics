"""Diagnostic only. Align rubrics before reading historical judgments. Never issue reward."""
import json,sys
from concurrent.futures import ThreadPoolExecutor
from statistics import mean
from pathlib import Path
from .gateway import ROOT,ask
from .generate import save,digest

ALIGN="""仅输出JSON {"pairs":[[新规则序号,旧规则序号],...]}。保守一对一匹配语义等价的验收判据，序号均从1开始。不得复用序号。只要条件、字段、交互状态或判定范围不一致就跳过。未覆盖留空。"""
BASE=ROOT/'evaluation/v2'


def project(q,folder,out):
    spec=json.loads((folder/(q['id']+'.json')).read_text())
    if spec['query']!=q['query']:
        raise ValueError('wrong query')
    old=[json.loads((ROOT/'evaluation/agent/standalone'/(r['run_id']+'.json')).read_text()) for r in q['runs']]
    terms=old[0]['terms']
    items=[i for i in spec['items'] if i['kind']!='trace']
    new=[i['statement'] for i in items]
    key=digest([terms,new])
    cache=out/'align'/(key+'.json')
    if cache.exists():
        pairs=json.loads(cache.read_text())
    else:
        raw,_=ask('gemini-3.8-flash',ALIGN,dict(old=dict(enumerate(terms,1)),new=dict(enumerate(new,1))))
        pairs={}
        for i,j in raw['pairs']:
            if 1<=i<=len(items) and 1<=j<=len(terms) and str(i) not in pairs and j not in pairs.values():
                pairs[str(i)]=j
        save(cache,pairs)
    scores=[]
    for r,a in zip(q['runs'],old):
        assert a['terms']==terms and len(a['rows'])==len(terms)
        baseline=mean(x[0] for x in a['rows'])
        if abs(baseline-a['score'])>1e-6:
            raise ValueError('historical score mismatch')
        rows=[dict(new=new[int(i)-1],old=terms[j-1],dimension=items[int(i)-1]['dimension'],
                   historical=a['rows'][j-1][:2]) for i,j in pairs.items()]
        total=sum(x['historical'][0] for x in rows)
        scores.append(dict(run=r['run_id'],baseline=baseline,matched=len(rows),count=len(new),
                           projected_range=[total/len(new),(total+len(new)-len(rows))/len(new)],rows=rows))
    save(out/(q['id']+'.json'),dict(version=spec['version'],scores=scores))
    print(q['id'],len(pairs),len(new),flush=True)


if __name__=='__main__':
    folder,out=map(Path,sys.argv[1:])
    qs=json.loads((ROOT/'debug_set.json').read_text())
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda q:project(q,folder,out),qs))
