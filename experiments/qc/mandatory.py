"""Mandatory human-QC verdicts, independent review and one weighted reward."""
from kline.scoring.atomic import read,save
from kline.legacy.human_qc import RULES
from kline.scoring.visual_pass import grade
from .root_review import review

# Existing visual assessments and location-specific findings share the same owners.
OWNER={'mark':'C','axis':'A','edge':'E','volume':'C','hover':'I','range':'U','requirements':'task'}
CHECK=""" 按八类逐一给出结论，每行严格为 [分数,理由,单个截图编号整数]。先扫默认状态，再看悬停、缩放、平移、边界和窄屏。注意文字或标签底色覆盖蜡烛、影线、均线或量柱，与反向遮挡分别核查。核实每个提示区域。不可对未要求的功能、不可见状态或单纯样式偏好臆测扣分。一个类别有多个独立问题，主行给最严重的一项，其他逐个放进顶层 extra 数组，每项格式 {"rule":1,"value":0.5,"ref":2,"why":"具体位置、对象及受损读数"}，无则为空数组。"""
VERIFY=""" 逐条核实覆盖方向，文字或底色本身清晰时仍可能挡住其他图元。按指定操作和区域检查，区分线条正常交叉与文字相交。光标替代、临时遮住非目标、存在等效完整读数、单纯样式偏好不扣。相同缺陷只归一个最具体项，已在客观项扣过的同一损失不重复。被遮挡对象不同须独立判断。拒绝也要保留编号并说明依据。"""

def checklist(items):
    by_id={x['id']:x['check'] for x in items}
    if len(items)!=len(RULES) or by_id!=RULES:
        raise ValueError('missing, duplicate or stale human_review rules')
    return {k:by_id[k] for k in RULES}

def inspect(ask,query,rules,shots,folder):
    events=[]
    for s in shots:
        name=next(folder.glob(f"E{s['id']}.*")).name
        events.append(dict(id=s['id'],call=s['action'],result=dict(image=name,review_only=s['hints'])))
    ids={s['id'] for s in shots}
    extras=[]
    def request(prompt,payload,imgs):
        reply=ask(prompt+CHECK,payload,imgs)
        if set(reply['rows'])!={str(i) for i in range(1,len(rules)+1)}:
            raise ValueError('exactly eight rows required')
        extras.clear()
        for e in reply.get('extra',[]):
            if (type(e['rule'])!=int or not 1<=e['rule']<=len(rules)
                or e['ref'] not in ids or e['value'] not in (0,.5)
                or not isinstance(e['why'],str) or not e['why'].strip()
                or e['value']<reply['rows'][str(e['rule'])][0]):
                raise ValueError('invalid additional finding')
            extras.append(e)
        return reply
    path=folder/'eight.json'
    grade(request,query,rules,events,folder,[],len(rules),path)
    result=dict(read(path),extra=extras)
    save(path,result)
    return result

def finish(ask,home,key,query,items,terms,base):
    rules=checklist(items)
    folder=home/'supplement'/key
    shots=base['shots']
    check=inspect(ask,query,rules,shots,folder)
    rules['task']=base['rules']['requirements']
    actions={s['id']:s['action'] for s in shots}
    proposals=[]
    def add(owner,row,source):
        value,why,ref=row
        if value<1:
            proposals.append(dict(rule=list(rules).index(owner)+1,why=why,ref=ref,
                                  action=actions[ref],source=source))
    for name,row in zip(check['rules'],check['rows']):
        add(name,row,'eight')
    for e in check['extra']:
        add(list(rules)[e['rule']-1],[e['value'],e['why'],e['ref']],'extra')
    raw=read(folder/'expanded.json')['rows']
    for name,row in zip(base['rules'],raw):
        add(OWNER[name],row,'base')
    for c in base['checks']:
        add(OWNER[c['target']],c['row'],'probe')
    images={i:next(folder.glob(f'E{i}.*')) for i in actions}
    objective=base['objective']
    assert len(terms)==len(objective)
    def verify(prompt,payload,imgs):
        payload['objective_losses']=[dict(rule=t,why=r[1]) for t,r in zip(terms,objective) if r[0]==0]
        return ask(prompt+VERIFY,payload,imgs)
    path=folder/'final_review.json'
    review(verify,query,list(rules.values()),proposals,images,path)
    groups=read(path)['groups']
    rows=[]
    for i,name in enumerate(rules,1):
        kept=[g for g in groups if g['rule']==i and g['value']<1]
        if kept:
            worst=min(kept,key=lambda g:g['value'])
            rows.append([worst['value'],'；'.join(g['why'] for g in kept),worst['ref']])
        else:
            rawrow=check['rows'][i-1] if name!='task' else raw[list(base['rules']).index('requirements')]
            rows.append(rawrow if rawrow[0]==1 else [1,'复核未保留本项扣分，详见分组依据',rawrow[2]])
    visual=sum(r[0] for r in rows)/len(rows)
    w=base['visualWeight']
    return dict(**({"v28Spec":base["v28Spec"]} if "v28Spec" in base else {}),objective=objective,objectiveTerms=terms,rules=rules,rows=rows,shots=shots,
                proposals=proposals,groups=groups,mandatory=check,visual=visual,visualWeight=w,
                baseline=base['score'],score=(sum(r[0] for r in objective)+w*visual)/(len(objective)+w))
