"""Final scoring boundary shared by standalone and archive evaluation."""
from copy import deepcopy
import re

# Existing eight-rule owners. An absent entry is diagnostic only.
OWNERS = dict(overlay='C', axis='A', event='O', stale='I', brush='I',
              alignment='U', empty='U', range_switch='I', period_switch='I',
              adjustment_label='D')
OBJECTIVES = dict(brush='拖选|拖动选|拉选|框选', stale='悬停|浮窗|悬浮|十字',
                  adjustment_label='复权',period_switch='日周|周线|周K',
                  range_switch='区间切换|切换区间')
LEVELS=('S0','S1','S2')

def primary(term):
    return re.split('。|验证要求|查证动作',term)[0]

def prior_level(row,objective):
    # A partial loss is local unless reviewed evidence establishes higher impact.
    if re.search('全图空白|主图完全缺失|无法打开主交付|全部无法操作',row[1]):
        return 'S0'
    return 'S1' if objective or row[0]==0 else 'S2'

def bind(f, terms):
    code=f['code']
    pattern=OBJECTIVES.get(code)
    if pattern:
        matches=[i for i,t in enumerate(terms) if re.search(pattern,primary(t),re.I)]
        if len(matches)==1:return matches[0]
    return OWNERS.get(code)

def adjudicate(base, impact):
    """Apply each cause once. Score each row once, preserving its original evidence."""
    if 'preReview' in base:raise ValueError('expected a pre-integration decision')
    result=deepcopy(base)
    objective,visual=result['objective'],result['rows']
    n=len(objective)
    terms=result['objectiveTerms']
    names=list(result['rules'])
    assert n==len(terms) and len(names)==len(visual)>0
    result['preReview']={k:deepcopy(base[k]) for k in ('objective','rows','score','visual')}
    result['impact']=impact
    events=[]
    held=[]
    seen=set()
    for item in impact['findings']:
        f=dict(item)
        code=f['code']
        if code=='stale' and not impact['coverage'].get('impact_states',{}).get('nearPointer'):
            held.append(dict(f,reason='未确认读数跟随指针'))
            continue
        if code=='brush' and not all(impact['coverage'].get('lostSelection') or [False]):
            f['level']='S1'
        target=bind(f,terms)
        if target is None:
            held.append(dict(f,reason='仅留证，未启用自动扣分'))
            continue
        idx=n+names.index(target) if isinstance(target,str) else target
        cause=(code,idx)
        if cause in seen:continue
        seen.add(cause)
        row=(objective+visual)[idx]
        old=row[0]
        new=min(old, .5 if f['level']=='S2' and idx>=n else 0)
        if old<1:row[1]+='；'+f['why']
        else:row[1]=f['why']
        if old==1:
            # Explicit evidence namespace, never cite a previous passing screenshot.
            row[2:]=['impact/'+code]
        row[0]=new
        events.append(dict(f,rubric=idx+1,before=old,after=new))
    levels={}
    for i,row in enumerate(objective+visual,1):
        if row[0]>=1:continue
        grades=[f['level'] for f in events if f['rubric']==i]
        if (base['objective']+base['rows'])[i-1][0]<1:
            grades.append(prior_level((base['objective']+base['rows'])[i-1],i<=n))
        levels[str(i)]=min(grades)
    w=result['visualWeight']
    v=sum(r[0] for r in visual)/len(visual)
    score=(sum(r[0] for r in objective)+w*v)/(n+w)
    result.update(score=score,visual=v,confirmed=events,advisory=held,
                  levels=levels,severity=min(levels.values(),default='OK'))
    return result

def finalize(base,page,query,folder,ask):
    from experiments.qc.impact import inspect
    return adjudicate(base,inspect(page,query,folder,ask=ask))
