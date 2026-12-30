from kline.legacy.render_probe import BASE,held,read,save,DATA,ROOT,ThreadPoolExecutor
from kline.legacy.render_check import fit,candles
from kline.legacy.p0_market import load_actor,scope,adjustment_anchor,stats
from kline.agent.p0_agent import atomic,Services,ask,Workspace
import re,sys,statistics,math,json

GEN="""只按题目生成K线产物的客观布尔验收规则，返回JSON {"rules":["..."]}。每项独立不可再分，悬浮同类字段合并，逐日明细同类字段合并，计算公式与数值要求合并。覆盖分析意图、实际操作后状态、价格口径、日期、标的、量价和细节。约18到32条。排除来源、取数时间、检索、引用、美观度。系统额外自动添加逐根蜡烛几何检查，不要重复。"""
GEOM='实际渲染的各日蜡烛实体及影线按交易日顺序与相应口径行情一致，已扣复权错误不重复扣'
VIS=['文字和气泡是否遮挡重要蜡烛或其他关键信息','文字、图表和布局是否清晰易读且符合题面视觉风格']


def generate(q):
    path=BASE/'rules'/(q['id']+'.json')
    if path.exists():return
    for _ in range(4):
        try:
            terms=ask(GEN+'只接受题面明确要求，禁止自行增加布局、实现技术、数据格式、分析载体、联动等限制。',q['query'])['rules']
            terms=[s for s in terms if not re.search('来源|取数时间|检索|引用',s)]
            assert len(terms)>10
            save(path,dict(objective=terms+[GEOM],subjective=VIS))
            return
        except (KeyError,ValueError,AssertionError):pass
    raise RuntimeError(q['id'])


if __name__=='__main__' and 'generate' in sys.argv:
    atomic.client=Services.load(ROOT.parent/'1214_model_api_config')
    with ThreadPoolExecutor(5) as pool:list(pool.map(generate,held()))

SYMS={'01':['AAPL.O'],'10':['JPM.N','BAC.N'],'K05':['300383.SZ'],'K06':['000060.SZ'],'K07':['002044.SZ']}


def evidence(q,r):
    t=r['run_id']
    ws=DATA/'tasks'/t/'workspace'
    raw=read(BASE/'draw'/(t+'.json'))
    data={}
    for sym in SYMS[q['id'].split('_')[-1]]:
        a=load_actor(ws,sym)['rows']
        start,end=scope(q['id'],q['query'],a)
        anchor=adjustment_anchor(q['query'],end)
        series={}
        for d,row in sorted(a.items()):
            if 'c' not in row:continue
            k=row['f']/a[anchor]['f'] if '前复权' in q['query'] else 1
            series[d]={x:v*k if x!='v' else v for x,v in row.items() if x in 'ohlcv'}
        view={d:v for d,v in series.items() if start<=d<=end}
        s=stats(view)
        s['lowDays']=[d for d in view if view[d]['l']==s['l']]
        s['highDays']=[d for d in view if view[d]['h']==s['h']]
        if s['pair']:
            peak,low=[view[d]['c'] for d in s['pair']]
            s['recoveryPct']=100*(s['c']-low)/(peak-low)
        closes=[v['c'] for v in series.values()]
        if any(d<start for d in series):
            rs=[100*(series[d]['c']/closes[i-1]-1) for i,d in enumerate(series) if d in view]
            mean,sd=statistics.mean(rs),statistics.stdev(rs)
            s.update(meanPct=mean,sdPct=sd,annualPct=sd*math.sqrt(250),outliers=sum(abs(x-mean)>2*sd for x in rs))
        plots=raw['plots']+(raw.get('BAC',[]) if sym=='BAC.N' else [])
        fits=[fit(candles(p),view) for p in plots]
        check=min(fits,key=lambda x:x.get('median',1e9))
        save(BASE/'held_geometry'/t/(sym+'.json'),check)
        brief={k:v for k,v in check.items() if k!='rows'}
        data[sym]=dict(summary=s,geometry=brief)
        print(t,sym,brief['status'],brief.get('checked'),len(brief.get('bad',[])),flush=True)
    save(BASE/'proof'/(t+'.json'),dict(reference=data,text=raw['text'],actions=raw['actions'],errors=raw['errors']))


if __name__=='__main__' and 'proof' in sys.argv:
    for q in held():
        for r in q['runs']:evidence(q,r)
