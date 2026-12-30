"""Evidence binder. Rules derive from query clauses, never from rollout IDs."""
import re,csv,math,statistics
from collections import Counter
from datetime import date
from kline.legacy.regress_probe import OUT,BASE,read,save,DATA,held
from kline.legacy.render_hold import SYMS,scope,load_actor,adjustment_anchor,stats
from kline.legacy.render_check import candles,fit

CONSIST='图中走势方向、统计数值与交付文字的解释一致，未作额外主张不扣分'
LABEL='主要图例和指标标签能正常显示有效内容，无未定义变量占位'
def rules(q):
    s=q['query']
    original=read(BASE/'rules'/(q['id']+'.json'))
    result=[]
    for term in original['objective']:
        if '逐日' in term and '明细' in term and not re.search('页面.*?明细表|底.*?明细表|下方.*?明细表',s):
            if '留' in s:
                term=term.replace('页面提供','交付中留有').replace('页面包含','交付中留有')+'。允许可复查的独立附件，不限制在网页内'
        if '悬停' in term or '悬浮' in term:
            term+='。检查首次移入，拖动后恢复不能抵消初始故障'
        if '同步' in term and '明细' in term:
            term+='。切换后连续缩放，仍同时显示的浮窗和明细须对应同一时段'
        if '汇总' not in term and '走势' in term and '分析' in term:
            term=term.replace('页面包含','交付中包含')
        result.append(term)
    # Shared correctness checks, conditional on the artifact actually displaying these elements.
    return dict(objective=result+[CONSIST,LABEL],subjective=original['subjective'])


def hue(color):
    if not color:return '?'
    if re.fullmatch('#[a-fA-F0-9]{6}',color):
        r,g,b=bytes.fromhex(color[1:])
    elif color.startswith('rgb'):
        r,g,b=map(int,re.findall(r'\d+',color)[:3])
    else:return '?'
    if r-max(g,b)>30:return '红'
    if g-r>30 and g>=b-12:return '绿'
    if max(r,g,b)-min(r,g,b)<45:return '灰'
    return '?'


def grid(plot,view):
    p=dict(plot)
    p['lines']=[x for x in p.get('lines',[]) if x[1]<p['height']*.85]
    options=[]
    for candidate in (plot,p):
        bars=candles(candidate)
        simple=[]
        for b in bars:
            if simple and b[0]-simple[-1][0]<1:
                simple[-1]=min(simple[-1],b,key=lambda x:x[2]-x[1])
            else:simple.append(b)
        options.extend(fit(seq,view) for seq in (bars,simple))
    return max(options,key=lambda r:(r.get('status')=='吻合',r.get('checked',0)))


def volume(plots,view):
    groups=[]
    for p in plots:
        levels={}
        for x,a,b,c,w in p.get('boxes',[]):
            if not all(math.isfinite(v) for v in [x,a,b]) or abs(a-b)<.05:continue
            levels.setdefault(round(max(a,b),1),{})[x]=(abs(b-a),hue(c))
        for level,g in levels.items():
            if len(g)>len(view)/2:
                combined={x:b for k,items in levels.items() if abs(k-level)<=1 for x,b in items.items()}
                for candidate in [g,combined]:
                    xs=sorted(candidate)
                    if len(view)<=len(xs)<=len(view)+2:
                        for start in range(len(xs)-len(view)+1):
                            groups.append({x:candidate[x] for x in xs[start:start+len(view)]})
    def assess(g):
        ordered=sorted(g.items())
        scales=[h/view[d]['v'] for d,(_, (h,_)) in zip(sorted(view),ordered) if view[d]['v']>0]
        ratio=statistics.median(scales)
        return [dict(day=d,x=x,h=h,color=c,expected=round(view[d]['v']*ratio,2),
                     error=round(abs(h-view[d]['v']*ratio),2)) for d,(x,(h,c)) in zip(sorted(view),ordered)]
    return min(map(assess,groups),key=lambda a:sum(x['error'] for x in a),default=[])


def market(q,w,sym):
    rows=load_actor(w,sym)['rows']
    start,end=scope(q['id'],q['query'],rows)
    base=adjustment_anchor(q['query'],end)
    view={}
    for d,row in sorted(rows.items()):
        if start<=d<=end and 'c' in row:
            ratio=row['f']/rows[base]['f'] if '前复权' in q['query'] else 1
            view[d]={k:v*ratio if k!='v' else v for k,v in row.items() if k in 'ohlcv'}
    return view


def weeks(view):
    groups={}
    for d,r in sorted(view.items()):groups.setdefault(date.fromisoformat(d).isocalendar()[:2],{})[d]=r
    return {max(g):stats(g) for g in groups.values()}


def compare(q,r):
    tid=r['run_id']
    name=tid+'.json'
    raw=read(OUT/'raw'/name)
    ws=DATA/'tasks'/tid/'workspace'
    terms=rules(q)['objective']
    facts={}
    notes=[]
    def fail(pattern,reason):
        owner=next((str(i) for i,t in enumerate(terms,1) if re.search(pattern,t)),None)
        if not owner:raise ValueError((tid,pattern))
        facts.setdefault(owner,[]).append(reason)
    detail={}
    evidence=dict(labels=raw['labels'],notes=notes,failures=facts,series={},csv={})
    html=(ws/r['pages'][0]).read_text('utf-8-sig')
    evidence['axisCode']=[line.strip()[:180] for line in html.splitlines()
        if len(line)<320 and re.search('ddBottom|dmin|越往|最长连续|volBot|undefined',line)][:15]
    for f in r['files']:
        if f.lower().endswith('.csv'):
            with (ws/f).open(encoding='utf-8-sig',newline='') as stream:
                table=list(csv.reader(stream))
            if table:evidence['csv'][f]=dict(header=table[0],n=len(table)-1,first=table[1][:14] if len(table)>1 else [],last=table[-1][:14])
    if raw['labels']:fail('主要图例','实际画布文字 '+str(raw['labels'][:2]))
    s=raw['states']
    initial=s['initial']
    old=read(BASE/'draw'/name)
    if initial['errors'] and not initial['reading'] and not old['actions'].get('initial') and initial['errors'][0] in old['errors']:
        fail('悬停|悬浮','两次冷启动的首次悬停均无读数，报错 '+initial['errors'][0])
    evidence['steps']={k:[v['tip'][:95],v['detail'][:85],v['errors'][:1]] for k,v in s.items()}
    if 'weekly' in s:
        for k,v in s.items():
            if not k.startswith('wheel'):continue
            dates=lambda text:set(re.findall(r'20\d\d-\d\d-\d\d',text))
            a,b=dates(v['tip']),dates(v['detail'])
            if a and b and not a&b:
                fail('同步.*|明细.*同步',k+' 同屏日期冲突 '+v['tip'][:30]+' / '+v['detail'][:30])
                break
    invalid=sum(not math.isfinite(x[1]) for p in raw['plots'] for x in p.get('boxes',[]))
    if invalid:notes.append(f'{invalid} 次矩形绘制纵坐标无效，检查量柱是否缺失')
    for sym in SYMS[q['id'].split('_')[-1]]:
        view=market(q,ws,sym)
        for period,values in [('daily',view)]+([('weekly',weeks(view))] if 'weekly' in raw else []):
            plots=raw['plots'] if period=='daily' else raw['weekly']
            if sym=='BAC.N' and old.get('BAC'):plots=old['BAC']
            check=min((grid(p,values) for p in plots),key=lambda x:x.get('median',1e9))
            if period=='daily' and check['status']!='吻合':
                alt=read(BASE/'held_geometry'/tid/(sym+'.json'))
                if alt['status']=='吻合':
                    notes.append('1280宽度未完整定位，采用1440宽度坐标，量柱另测')
                    check=alt
            bars=volume(plots,values)
            rows=check.get('rows',[])
            mismatch=[]
            diff=[]
            if check['status']=='吻合':
                for row in rows:
                    color=hue(row['color'])
                    day=row['day']
                    expect={1:'红',-1:'绿',0:'灰'}[row['direction']]
                    if color!='?' and color!=expect:mismatch.append([day,expect,color,row['color']])
                    if len(bars)==len(rows):
                        bar=bars[sorted(values).index(day)]
                        if '?' not in (color,bar['color']) and bar['color']!=color:diff.append([day,color,bar['color']])
            if '红阳绿阴' in q['query'] and mismatch:
                fail('蜡烛.*红',f'{len(mismatch)}根颜色错误，交易日、预期、实际和颜色值 {mismatch[:2]}')
            if re.search('同色|同.*阴阳色',q['query']) and diff:
                fail('成交量.*颜色',f'蜡烛与量柱颜色不一致 {diff[:3]}')
            key=sym+' '+period
            detail[key]=dict(geometry=check,volume=bars)
            if bars and rows and len(rows)==len(bars) and not any('1440' in x for x in notes):
                delta=max(abs(a['x']-b['x']) for a,b in zip(rows,bars))
                if delta>2:notes.append(f'{key} 量价最大横向偏差 {delta:.1f} 像素，需复核独立画布原点')
            evidence['series'][key]=dict(status=check['status'],matched=len(rows),expected=len(values),volumeBars=len(bars),
                volumeResiduals=sum(v['error']>2 for v in bars),wrongColors=mismatch[:2],volumeColors=diff[:2])
    save(OUT/'geometry'/name,detail)
    save(OUT/'evidence'/name,evidence)
    print(tid,list(facts),[(x['matched'],x['volumeBars'],x['volumeResiduals']) for x in evidence['series'].values()])


if __name__=='__main__':
    for q in held():
        save(OUT/'rules'/(q['id']+'.json'),rules(q))
        for r in q['runs']:compare(q,r)
