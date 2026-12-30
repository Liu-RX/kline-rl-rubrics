"""Publish all decisions with first pass and review provenance."""
import re
from kline.legacy.loop_categories import annotate
from statistics import mean
from kline.legacy.loop_rules import LOOP, read, save, OUT, json

def verify_tip(rule,tip):
    if not all(x in rule for x in ['悬浮框','MA20','MA5','昨收','OHLC','股单位']):return
    if not re.match(r'\d{4}-\d\d-\d\d',tip):return
    vals={}
    for key in ['开盘','最高','最低','收盘','昨收','涨跌幅','成交量','MA5','MA20']:
        m=re.search(r'(?m)^'+key+r'\s+([-+0-9.,]+)(%| 股)?$',tip)
        if not m or (key=='成交量' and m[2]!=' 股') or (key=='涨跌幅' and m[2]!='%'):return
        vals[key]=float(m[1].replace(',',''))
    if vals['昨收']<=0:return
    calc=(vals['收盘']/vals['昨收']-1)*100
    if abs(calc-vals['涨跌幅'])<=.005:
        return f"初次悬停 {tip[:10]} 实测九项齐全，含成交量（股）、MA5 {vals['MA5']}、MA20 {vals['MA20']}。由显示收盘 {vals['收盘']} 和昨收 {vals['昨收']} 复算 {calc:.4f}%，与显示一致。"

def explain_precision(reason,returns):
    errors={k:v for k,v in returns.items() if abs(v['error'])>.005}
    if reason and len(errors)>1:
        day=max(errors,key=lambda d:abs(errors[d]['error']))
        v=errors[day]
        if abs(v['error'])>.01:
            return reason+f"按行情参照精度复算有 {len(errors)} 天偏差超过 0.005 个百分点，{day} 参照 {v['expected']}%，页面 {v['actual']}%，偏差超过 0.01 个百分点。"

def debug_cases():
    src=(OUT.parent/'p0/dashboard/data.js').read_text('utf8')
    def data(key):
        return json.JSONDecoder().raw_decode(src.split('window.'+key+' =',1)[1].lstrip())[0]
    cases={q['id']:q for q in data('ATOMIC')}
    picks={'kline_05':'R01 回撤标注遮挡，R02、R05 复权偏差',
           'kline_extra_K04':'R03 两日高低价和成交量错位',
           'kline_09':'R01 周线悬停起始日期错误',
           'kline_extra_K02':'R01 悬停涨跌幅偏差'}
    for key,note in picks.items():
        cases[key]['debugNote']=note
    return [cases[k] for k in picks],data('SCREENING'),data('QC')

def build():
    qs=json.loads((OUT/'dashboard/data.js').read_text('utf8').split('=',1)[1].strip().rstrip(';'))
    blind={k:v for p in (LOOP/'blind').glob('*.json') for k,v in read(p).items()}
    for q in qs:
        spec=q['rules']=read(LOOP/'rules'/(q['id']+'.json'))
        n=len(spec['objective'])
        terms=spec['objective']+spec['subjective']
        for r in q['runs']:
            t=r['id']
            f=t+'.json'
            def get(d):
                p=LOOP/d/f
                return read(p) if p.exists() else {}
            obj=get('objective')['rows']
            vis=get('visual')['rows']
            review=get('review_visual')
            o=obj|get('review_objective').get('rows',{})
            final=get('resolved')
            v=review['rows']|{k:x for k,x in final.items() if k!='claim'}
            if 'claim' in final:
                i,=[i for i,x in enumerate(spec['objective'],1) if '文字分析' in x and '矛盾' in x]
                o[str(i)]=final['claim']
            initial=read(OUT/'raw'/f)['states']['initial']
            for k,x in o.items():
                if not x[0] and not initial['errors']:
                    detail=verify_tip(terms[int(k)-1],initial['tip'])
                    if detail:
                        reason=explain_precision(detail,read(OUT/'metrics'/f)['returns'])
                        if reason:o[k]=[0,reason]
            assert all(o[k][0]==0 for k in r['facts'])
            def ordered(a,b):
                return [a[str(i+1)] for i in range(n)]+[b[str(i+1)] for i in range(4)]
            rows=ordered(o,v)
            first=ordered(obj,vis)
            changes=[]
            for i,(score,reason) in enumerate(rows):
                assert score in ((0,1) if i<n else (0,.5,1)) and reason
                old=r['rows'][i][0] if i<min(n,len(r['rows'])-2) else None
                if (old is None and score<1) or (old is not None and score!=old):
                    changes.append(dict(rule=i+1,old=old,new=score,reason=reason))
            shots={k:'../shots/'+t+'/'+s+'.png' for k,s in [('D','default'),('图表居中','center'),('缩放','zoom'),('缩放居中','centerzoom')]}
            crops={}
            for mode,items in get('probes').items():
                for x in items:
                    if x.get('crop'):
                        title=('默认' if mode=='default' else '缩放')+f" · {x['text']} · {len(crops)+1}"
                        crops[title]=shots[title]='../shots/'+t+'/'+x['crop']
            updates=[c for c in changes if c['new']<1]
            r.update(before=r['score'],score=mean(x[0] for x in rows),rows=rows,rules=terms,firstPass=first,
                     reviewed=list(range(1,len(rows)+1)),blind=blind[t],note=review.get('feedback',''),
                     changes=changes,audit=dict(updates=updates),shots=shots,crops=crops,edges=get('edges'),
                     actions={k:'默认视图' if k=='D' else k for k in shots})
            save(LOOP/'published'/f,r)
        print(q['title'],[round(r['score']*100,2) for r in q['runs']])
    page=LOOP/'dashboard'
    page.mkdir(exist_ok=True)
    html=(OUT/'dashboard/index.html').read_text('utf8').replace('留出集','视觉复核').replace('src="app.js"','src="../../regression/dashboard/app.js"').replace('新扣分','改判或视觉扣分')
    debug,library,stats=debug_cases()
    for q in qs+debug:
        annotate(q)
    html=html.replace('<script defer src="data.js">','<link rel="stylesheet" href="pipeline.css">\n  <script defer src="app.js"></script>\n  <script defer src="data.js">')
    html=html.replace('<a href="#comparison">客观复核', '<a href="#generation">规则生成</a><a href="#comparison">判分复核')
    html=html.replace('<a href="#overview">总览', '<a href="../../agent/dashboard/index.html">新版 Agent 调试集</a><a href="#overview">总览')
    html=html.replace('<div class="group-filter"', '''<div class="group-filter" role="group" aria-label="选择样本集">
        <button type="button" data-set="all" aria-pressed="true">全部</button>
        <button type="button" data-set="held" aria-pressed="false">留出集</button>
        <button type="button" data-set="dev" aria-pressed="false">调试集</button>
      </div>
      <div class="group-filter"''').replace('改判或视觉扣分','复核变化').replace('逐根质检','质检证据')
    (page/'index.html').write_text(html,'utf8')
    payload=dict(LOOP=True,ATOMIC=qs+debug,SCREENING=library,DEBUG_STATS=stats)
    (page/'data.js').write_text(''.join('window.'+k+'='+json.dumps(v,ensure_ascii=False,allow_nan=False)+';' for k,v in payload.items()),'utf8')
    runs=[r for q in qs for r in q['runs']]
    for k in ['before','score']:
        print(k,mean(r[k] for r in runs),sum(r[k]==1 for r in runs),[len(set(r[k] for r in q['runs'])) for q in qs])
    for k in ['firstPass','rows']:
        print(k,[sum(x[0]<1 for r in runs for x in r[k][s]) for s in (slice(None,-4),slice(-4,None))])
    print('changed',sum(a[0]!=b[0] for r in runs for a,b in zip(r['firstPass'],r['rows'])))
if __name__=='__main__':build()
