"""Focused review of explicit claims, with independent threshold and sign checks."""
from kline.legacy.regress_judge import *
from kline.legacy.regress_metrics import batch


def underwater(view):
    peak=current=longest=0
    for d,row in sorted(view.items()):
        peak=max(peak,row['c'])
        current=current+1 if row['c']<peak else 0
        longest=max(longest,current)
    return longest


def claims(q,r):
    tid=r['run_id']
    f=tid+'.json'
    w=DATA/'tasks'/tid/'workspace'
    m=read(OUT/'metrics'/f)
    evidence=read(OUT/'evidence'/f)
    terms=rules(q)['objective']
    source=(w/'final_answer.md').read_text('utf-8-sig') if (w/'final_answer.md').exists() else ''
    lines=[s[:250] for s in source.splitlines()+evidence['axisCode'] if re.search('水下|越往|超过|往下|越低|越高',s)]
    slopes=[g for g in m['axes'] if g['x']>0 and len(g['ticks'])>=3]
    streak={sym:underwater(market(q,w,sym)) for sym in SYMS[q['id'].split('_')[-1]]}
    facts={}
    criterion=str(terms.index(CONSIST)+1)
    for s in lines:
        limit=re.search(r'最长(?:连续)?水下(?:天数)?(?:均|都)超过\s*(\d+)\s*天',s)
        if limit and min(streak.values())<=int(limit[1]):
            facts[criterion]=f'原文称均超过{limit[1]}天，复算为{streak}，相等不满足严格大于'
        if re.search('越往下越(?:惨|深|差)',s) and '回撤' in s and slopes and all(g['negativeAboveZero'] for g in slopes):
            facts[criterion]='原文称回撤越往下越惨，但实绘负刻度在零刻度上方，画布Y向下增加 '+str(slopes[0]['ticks'])
    alerts={d:v for d,v in m['returns'].items() if abs(v['error'])>.005001}
    required={}
    if len(streak)>1 or facts:required[criterion]=terms[int(criterion)-1]
    if alerts:
        key=next(str(i) for i,x in enumerate(terms,1) if re.search('悬浮|悬停提示框',x))
        required[key]=terms[int(key)-1]
    data=dict(lines=lines,axes=slopes,streak=streak,alerts=alerts,required=required,failures=facts)
    save(OUT/'claims'/f,data)
    if not required:return
    prompt="""按required逐项复核。只返回JSON {"rows":{"编号":[0或1,"简短数值依据"]}}。图文矛盾须有明确原文和实际反证。负值向上绘图本身不扣，无反向文字声明就通过。failures为已有反证，必须扣对应项。streak是最长连续水下交易日。浮窗涨跌幅以原始精度算后舍入，alerts单位百分点，题面未规定精度，偶发最后一位差异仅提示，反复偏差且有绝对误差大于0.01个百分点时扣悬停项。"""
    path=OUT/'corrections'/f
    digest=hashlib.sha256((prompt+json.dumps(data)+atomic.MODEL).encode()).hexdigest()
    if path.exists() and read(path)['digest']==digest:return
    for _ in range(5):
        try:
            rows=accept(ask(prompt,data)['rows'],required,facts)
            if criterion in rows and criterion not in facts and not rows[criterion][0] and re.search('向上|倒置|方向',rows[criterion][1]):
                raise ValueError('无明确反证')
            save(path,dict(rows=rows,digest=digest))
            return
        except (KeyError,ValueError,TypeError):continue
    raise RuntimeError(tid)


if __name__=='__main__':
    atomic.client=Services.load(ROOT.parent/'1214_model_api_config')
    with ThreadPoolExecutor(6) as pool:list(pool.map(lambda job:claims(*job),[(q,r) for q in held() for r in q['runs']]))
