"""Swap only subjective rows using frozen autonomous judgments, then open blind labels."""
from .step_trial import D,F,QS,read,save
from .step_report import paired
from rollout.metrics import read as primary
from statistics import mean

def run():
    arms={'guard':{},'visual':{}}
    for q in QS:
        for case in sorted((F/'B').glob(q+'__*')):
            key=case.name
            old=read(D/'guard'/(key+'.json'))
            items=read(case/'criteria.json')['items']
            auto=primary('B',key)['rows']
            assert [t['id'] for t in items]==[r['id'] for r in auto]
            rows=old['rows'].copy()
            for t,r in zip(items,auto):
                if not t['visual']:continue
                i=t['id']
                assert i>old['n'] and r['score'] in (0,.5,1)
                rows[i-1]=[r['score'],r['why'],'visual',r.get('shot')]
                arms['guard'][key,i]=old['rows'][i-1][0]
                arms['visual'][key,i]=r['score']
            save(D/'visual-results'/(key+'.json'),dict(rows=rows,n=old['n']))
    refs={(r['key'],r['id']):r['score'] for r in read(D/'blind.json')}
    assert refs.keys()==arms['guard'].keys()
    for arm,data in arms.items():
        print(arm,paired({k:mean(v for (name,i),v in data.items() if name==k) for k,i in data}))
        for excluded in [set(),{k for k,v in refs.items() if v==0}]:
            pairs=[(refs[k],v) for k,v in data.items() if k not in excluded]
            print(len(pairs),'agree',sum(x==y for x,y in pairs),'hit',sum(x<1 and y<1 for x,y in pairs),'fp',sum(x==1 and y<1 for x,y in pairs),'mae',mean(abs(x-y) for x,y in pairs))
if __name__=='__main__':run()
