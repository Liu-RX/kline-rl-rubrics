"""Shadow rewards computed on the same paid causes, with no access to labels."""
from collections import Counter

def causes(d):
    roots={}
    for a in d['ledger']:
        if a.get('actual') not in ('S0','S1','S2'):continue
        g=a['group']
        roots[g]=min([roots.get(g,'S2'),a['actual']]+[e['level'] for e in a.get('confirmed',[])])
    return [(a['id'],roots[a['group']],a['why']) for a in d['ledger'] if a['points']>0]

def scores(d):
    c=Counter(s for _,s,_ in causes(d))
    gate=any(a.get('gate') and a.get('actual') in ('S0','S1','S2') for a in d['ledger'])
    fixed=max(0,100-20*c['S0']-10*c['S1']-c['S2'])
    return dict(S0=c['S0'],S1=c['S1'],S2=c['S2'],cap=round(100*d['score'],5),
                raw=0 if gate else round(100*d['uncapped'],5),fixed=0 if gate else fixed,
                hybrid=0 if gate else max(0,round(100*d['uncapped']-20*c['S0']-5*c['S1'],5)))
