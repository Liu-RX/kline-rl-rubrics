"""Compare independently extracted display readings with Decimal calculations."""
import csv,re
from decimal import Decimal as D,ROUND_HALF_UP
from .tools import compute
from .trial import BASE,load


def comparison(name,expected,reading):
    text=reading.replace('−','-').replace('％','%').strip()
    pct=name.endswith('_pct')
    if not re.fullmatch(r'[+-]?\d+(?:\.\d{1,12})?%?',text) or pct!=text.endswith('%'):
        return None
    seen=D(text.rstrip('%'))
    if name=='drawdown_pct':
        seen=abs(seen)
    return int(expected.quantize(D(1).scaleb(seen.as_tuple().exponent),rounding=ROUND_HALF_UP)==seen)


def market(sources,plan):
    sym=plan['symbol'].upper()
    start,end,anchor=[plan[k] for k in ('start','end','anchor')]
    by_day={}
    files=[]
    for meta,rows in sources.values():
        code=meta['symbol'].upper()
        if code!=sym and code.split('.')[0]!=sym:continue
        if 'factor' not in meta['fields'] and anchor:continue
        files.append(meta['path'])
        for r in rows:
            prev=by_day.get(r['date'])
            if prev and any(D(prev[k])!=D(r[k]) for k in prev.keys()&r.keys()-{'date'}):
                raise ValueError('同标的底稿冲突')
            by_day[r['date']]={**(prev or {}),**r}
    dates=sorted(by_day)
    win=[d for d in dates if start<=d<=end]
    if len(win)<2 or (anchor and anchor not in by_day):
        raise ValueError('缺同标的窗口或指定基准日因子')
    base=D(by_day[anchor]['factor']) if anchor else D(1)
    def price(d,key='close'):
        r=by_day[d]
        return D(r[key])*(D(r['factor']) if anchor else 1)/base
    bars=[dict(date=d,close=str(price(d))) for d in win]
    stats=compute(bars)
    expected={k:D(stats[k]) for k in ['return_pct','drawdown_pct','ma20','bias_pct'] if k in stats}
    expected.update(close0=price(win[0]),short_ma=price(win[0]))
    idx=dates.index(win[0])
    if idx>=19:
        expected['warm_ma']=sum(price(d) for d in dates[idx-19:idx+1])/20
        expected['delta']=expected['close0']-expected['warm_ma']
    changes=[d for a,d in zip(win,win[1:]) if by_day[d].get('factor')!=by_day[a].get('factor')]
    return expected,dict(files=files,first=win[0],last=win[-1],count=len(win),warmup=idx,
                         factor_changes=changes,anchor=anchor,base=str(base),peak=stats['peak'],trough=stats['trough'],
                         first_raw=by_day[win[0]]['close'],first_factor=by_day[win[0]].get('factor'))


def ledger(t,key,plan):
    claims=load(BASE/'extract'/(key+'.json'))['claims']
    if 'short_ma' in claims:claims['close0']=claims['short_ma']
    try:
        expected,meta=market(t.sources,plan)
    except (ValueError,KeyError,ArithmeticError) as e:
        return dict(error=str(e),readings=claims)
    for n in t.ws.files:
        if not n.endswith('.csv'):continue
        rows=csv.DictReader(t.ws.text(n).splitlines())
        for r in rows:
            if r.get('日期',r.get('date'))!=meta['first']:continue
            col=next((k for k in ['close_adj','adj_close','前复权收盘','收盘(前复权)','收盘_前复权','close'] if k in r),None)
            if col:
                claims['close0']=[n+' '+meta['first']+' '+col,r[col]]
                break
    tests={}
    for name,value in expected.items():
        quote,reading=claims.get(name,('',''))
        tests[name]=dict(expected=str(value),reading=reading,quote=quote,score=comparison(name,value,reading))
    return dict(source=meta,tests=tests)
