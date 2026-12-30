"""Replay one optional evidence source on V1 standalone. Never overwrite V1."""
from .step_trial import D,F,QS,ROOT,read,save
from .step_report import paired
from statistics import mean
from rollout.rulings import judge
from rollout.metrics import anchors
from rollout.financial import calculate
import sys

def apply(stage,prev):
    records={}
    for q in QS:
        for case in sorted((F/'B').glob(q+'__*')):
            key=case.name
            spec=read(case/'criteria.json')
            terms={i['id']:i['statement'] for i in spec['items'] if not i['visual']}
            v1=read(ROOT/'evaluation/agent/standalone'/f'{key}.json')
            assert v1['terms']==[r['statement'] for r in spec['items']]
            rows=read(D/prev/(key+'.json'))['rows'] if prev else v1['rows']
            evidence={}
            changes=[]
            if stage=='controls':
                from rollout.recover import interactions
                evidence=interactions(case,terms)
                # Additional probes expose coverage only. A pixel change is not a failure.
                actions=read(F/'recovery'/key/'actions.json')
                controls=read(D/stage/key/'controls.json')
                print(key,len(actions),len(controls),sum('error' in a for a in actions+controls))
            if stage=='guard':
                from kline.scoring.v1_finance import verify
                from rollout.experiment import DATA
                symbol=read(D/'evidence/market'/f'{key}.json')['symbol']
                evidence=verify(DATA/'tasks'/key/'workspace',symbol,terms)
            if stage=='finance':
                # Blind extraction supplies literal displayed values, never previous verdicts.
                claims=read(F/'recovery'/key/'review.json')['claims']
                evidence=judge(case,spec,dict(claims=claims))
                save(D/stage/'market'/f'{key}.json',calculate(case,spec['query']))
            for i,event in evidence.items():
                assert i in terms
                if rows[i-1][0]!=event['score']:
                    changes.append([i,rows[i-1][0],event['score'],event['why']])
                    rows[i-1]=[event['score'],event['why'],stage,event['source']]
            records[key]=dict(rows=rows,changes=changes,evidence=evidence,n=len(terms))
            save(D/stage/(key+'.json'),records[key])
    report(stage,records)

def report(stage,records):
    refs=anchors()
    for path in sorted(F.glob('supp_*.json')):
        for r in read(path):refs[r['key'],r['id']]=dict(r,visual=False)
    for group in ['objective','visual']:
        scores={}
        checks=[]
        for k,d in records.items():
            n=d['n']
            scores[k]=mean(x[0] for x in (d['rows'][:n] if group=='objective' else d['rows'][n:]))
            for i,r in enumerate(d['rows'],1):
                ref=refs.get((k,i))
                if ref and ref['visual']==(group=='visual'):checks.append((ref['score'],r[0]))
        print(stage,group,paired(scores),len(checks),'match',sum(x==y for x,y in checks),'hit',checks.count((0,0)),'fp',checks.count((1,0)))
    print('evidence',sum(len(d['evidence']) for d in records.values()))
    for k,d in records.items():
        if d['changes']:print(k,d['changes'])
if __name__=='__main__':apply(*sys.argv[1:3])
