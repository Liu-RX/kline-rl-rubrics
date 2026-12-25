"""Shadow rewards from frozen judgments. Never read human annotations."""
from collections import defaultdict
from .geometry import DATE


def scores(d):
    # A single coarse row may already mention the probes. Never add it again.
    grouped=defaultdict(dict)
    for item in d['checks']:
        h=item['hint']
        kind=h['kind']
        if kind=='date_clip' or (kind=='canvas_edge' and DATE.fullmatch(h['label'])):
            kind='date_clip'
        by_kind=grouped[item['target']]
        by_kind[kind]=max(by_kind.get(kind,0),1-item['row'][0])
    losses=dict(minimum=0,additive=0,capped=0)
    for k,row in zip(d['rules'],d['rows']):
        worst=1-row[0]
        more=max(0,sum(grouped[k].values())-worst)
        losses['minimum']+=worst
        losses['additive']+=worst+more
        losses['capped']+=worst+min(.5,.5*more)
    w=d['visualWeight']
    n=len(d['objective'])+w
    fixed=sum(r[0] for r in d['objective'])
    results={k:(fixed+w*max(0,1-loss/len(d['rows'])))/n for k,loss in losses.items()}
    assert abs(results['minimum']-d['score'])<1e-8
    return results
