"""Use only saved market tables. No request, cache or event metadata."""
import json
from datetime import date
from decimal import Decimal as D, InvalidOperation
from statistics import stdev

FIELDS=dict(close='ths_close_price_stock',open='ths_open_price_stock',
            low='ths_low_stock',high='ths_high_price_stock',factor='ths_af_stock',
            volume='ths_vol_stock',amount='ths_amt_stock')


def series(ws):
    sources={}
    if ws:
        for name,p in ws.files.items():
            if p.suffix!='.json' or p.stat().st_size>12000000:
                continue
            try:
                data=json.loads(ws.text(name))
            except (ValueError,UnicodeError):
                continue
            if not isinstance(data,dict) or not isinstance(data.get('tables'),list):
                continue
            for idx,t in enumerate(data['tables']):
                try:
                    times=t['time']
                    if len(times)<2 or any(date.fromisoformat(d).isoformat()!=d for d in times):
                        continue
                    if sorted(set(times))!=times:
                        continue
                    cols={k:t['table'][v] for k,v in FIELDS.items() if v in t['table']}
                    if 'close' not in cols or any(len(v)!=len(times) for v in cols.values()):
                        continue
                    rows=[dict(date=d,**{k:str(D(str(v[j]))) for k,v in cols.items() if v[j] is not None})
                          for j,d in enumerate(times)]
                    if any('close' not in r or not D(r['close']).is_finite() or D(r['close'])<=0 for r in rows):
                        continue
                    meta=dict(path=name,table=idx,symbol=t['thscode'],start=times[0],end=times[-1],
                              count=len(times),fields=list(cols))
                    sources[str(len(sources)+1)]=(meta,rows)
                except (KeyError,TypeError,ValueError,InvalidOperation):
                    continue
    return sources


def calculate(sources,c):
    from .tools import compute
    meta,data=sources[str(c['series'])]
    rows=[r.copy() for r in data if c.get('start','')<=r['date']<=c.get('end','9999')]
    if len(rows)<2:
        raise ValueError('need two or more observations')
    mode=c.get('basis','as_saved')
    if mode not in ('as_saved','factor_end'):
        raise ValueError('unknown basis')
    if mode=='factor_end':
        if not all(D(r.get('factor','0'))>0 for r in rows):
            raise ValueError('missing factor')
        for r in rows:
            for k in ('open','high','low','close'):
                if k in r:
                    r[k]=str(D(r[k])*D(r['factor'])/D(rows[-1]['factor']))
    # Only convert volume when the unit is supplied explicitly.
    unit=c.get('volume_unit')
    for r in rows:
        if not unit:
            r.pop('volume',None)
        elif 'volume' in r:
            r['volume']=str(D(r['volume'])*{'shares':1,'lots100':100}[unit])
    facts=compute(rows)
    changes=[(D(b['close'])/D(a['close'])-1)*100 for a,b in zip(rows,rows[1:])]
    def stats(values,dates):
        result=dict(n_returns=len(values),first_return_date=dates[0])
        mu=sum(values)/len(values)
        if len(values)>1:
            sigma=stdev(values)
            outliers=[d for d,v in zip(dates,values) if abs(v-mu)>2*sigma]
            result.update(mean_pct=str(mu),sample_sd_pct=str(sigma),ddof=1,
                          annualized_pct={str(n):str(sigma*D(n).sqrt()) for n in (250,252)},
                          outside_2sd=len(outliers),outlier_dates=outliers)
        return result
    dates=[r['date'] for r in rows]
    facts.update(n_prices=len(rows),without_previous=stats(changes,dates[1:]),with_previous=None)
    prev=next((r for r in reversed(data) if r['date']<dates[0]),None)
    if prev and (mode=='as_saved' or D(prev.get('factor','0'))>0):
        price=D(prev['close'])
        if mode=='factor_end':
            price=price*D(prev['factor'])/D(rows[-1]['factor'])
        first=(D(rows[0]['close'])/price-1)*100
        facts['with_previous']=dict(prev_date=prev['date'],prev_close=str(price),first_pct=str(first),
                                     **stats([first]+changes,dates))
    return dict(origin='actor_workspace',source=meta,basis=mode,volume_unit=unit,**facts)
