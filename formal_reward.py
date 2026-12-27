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

FINANCE=dict(repo_days=r'计息|实际占款',volume_direction='涨跌归因|量价归因|放量.*缩量',
             drawdown='最大回撤|最大下跌段',ohlc='复权.*计算|复权.*价格|开高低收',
             shares='成交量.*单位|单位.*成交量',high_date='最高价.*日期|最高价.*交易日',
             high='最高价',low='最低价',mean_volume='日均成交量|平均成交量',
             day_sum='上涨.*下跌.*天数|涨跌天数',peak_volume='放量倍数|放量比例|成交量增幅',
             trade_wins='胜率',signal_timing='成交时点|交易信号|买卖规则',
             profit_identity='总盈亏',holding_period='持有时间|持股时间',close_extreme='收盘日')
FINANCE['return']='涨跌幅|收益率'

def bind(f, terms):
    code=f['code']
    pattern=FINANCE.get(code)
    if re.fullmatch('ma[1-9][0-9]*',code):
        n=code[2:]
        pattern=rf'(?<![0-9])(?:MA\s*{n}(?!\d)|{n}日(?:移动)?均线)'
    if pattern:
        # Non-requested claims belong to task consistency, not unrelated rubrics.
        hits=[i for i,t in enumerate(terms) if re.search(pattern,primary(t),re.I)]
        if len(hits)==1 and f['level']!='S2':return hits[0]
        return 'task'
    pattern=OBJECTIVES.get(code)
    if pattern:
        matches=[i for i,t in enumerate(terms) if re.search(pattern,primary(t),re.I)]
        if len(matches)==1:return matches[0]
    return OWNERS.get(code)

def rebuttal(term,why,impact):
    """Remove a contradicted single-cause loss, never overrule a separate defect."""
    if re.search('；|此外|且未|另有|同时未|但未|也未|无法交互|无法离线',why):return
    states=impact.get('coverage',{}).get('impact_states',{})
    chart=states.get('initial') or {}
    tip=(states.get('pointer') or [{}])[0]
    if (re.search('主图|绘制|打开',primary(term)) and re.search('未.*绘制|未.*渲染|仅有文字|只有表格|没有.*主图',why)
            and chart.get('series',0)>=8 and chart.get('ticks',0)>=2 and tip.get('day')
            and all(w in tip.get('detail','') for w in '开高低收')
            and impact.get('coverage',{}).get('hover',0)>=2):
        return '主图已渲染，检测到日期、价格刻度、连续图柱及悬停 OHLC。','start.jpg'
    if not re.search('成交量',primary(term)) or not re.search('换算|折合|四舍五入',why):return
    if re.search('日期不|最大日错|错位|来源不|单位缺失|无法追溯',why):return
    plain=re.sub(r'[,\s]','',why)
    for c in impact.get('finance',{}).get('checks',[]):
        if c['code']=='shares' and not c['fail'] and c.get('peak'):
            raw=str(int(c['peak']['value']))+'股'
            if raw in plain and c['shown']+'万手' in plain:
                return f"{raw} = {c['expected']} 万手，按展示精度舍入为 {c['shown']} 万手。",'shares'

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
    result['reversals']=[]
    for i,row in enumerate(objective):
        if row[0]!=0:continue
        evidence=rebuttal(terms[i],row[1],impact)
        if evidence:
            why,key=evidence
            result['reversals'].append(dict(rubric=i+1,why=why,original=row[1]))
            row[:]=[1,why,'impact/'+key]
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
    result['financialEvidence']=dict(
        status='checked' if impact.get('finance',{}).get('checks') or impact.get('reconciliation') or
               impact.get('coverage',{}).get('impact_consistency') else 'not_verified',
        checks=impact.get('finance',{}).get('checks',[]),
        scope='独立计算和页面对照；未匹配的数值维持原判，不视为复算通过')
    result.update(score=score,visual=v,confirmed=events,advisory=held,
                  levels=levels,severity=min(levels.values(),default='OK'))
    return result

def finalize(base,page,query,folder,ask):
    from experiments.qc.impact import inspect
    return adjudicate(base,inspect(page,query,folder,ask=ask))
