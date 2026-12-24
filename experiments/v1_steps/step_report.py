"""Score comparison only. Independent checks never enter a judge."""
from .step_trial import D,QS,read,save
from statistics import mean
from itertools import combinations

def paired(scores):
    diffs=[abs(a-b) for q in QS for a,b in combinations([v for k,v in scores.items() if k.startswith(q+'__')],2)]
    assert len(diffs)==30
    return dict(mean=round(100*mean(scores.values()),2),distinct=sum(x>0 for x in diffs),gap=round(100*mean(diffs),2))

def generation(arm):
    folder=D/arm
    scores={}
    calls=[]
    losses=[]
    counts=[]
    for q in QS:
        spec=read(folder/(q+'.json'))
        counts.append(len(spec['objective']))
        calls.extend(spec['calls'])
        for n in range(1,6):
            key=f'{q}__r{n:02d}'
            run=folder/'runs'/key
            rows=read(run/'merged.json')
            terms=spec['objective']+spec['subjective']
            assert read(run/'decision.json')['terms']==terms and len(terms)==len(rows)
            calls.extend(read(run/'usage.json'))
            obj=rows[:counts[-1]]
            scores[key]=mean(x[0] for x in obj)
            for i,(term,row) in enumerate(zip(terms,obj),1):
                if not row[0]:losses.append([key,i,term,row[1]])
    out=dict(**paired(scores),counts=counts,scores=scores,losses=losses,calls=len(calls),
             tokens=sum(c['usage']['total_tokens'] for c in calls))
    save(folder/'summary.json',out)
    print(arm,counts,paired(scores),len(losses),len(calls),out['tokens'])

if __name__=='__main__':
    for a in ('base','expert','bounded'):
        if len(list((D/a/'runs').glob('*/merged.json')))==15:generation(a)
