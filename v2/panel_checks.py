"""Check sampled weekly candles and selected intervals against the delivered daily series."""
import csv,re
from datetime import date
from decimal import Decimal as D
from .ledger import comparison
from .trial import BASE,DATA,load
from .workspace import Workspace

DATE=r'\d{4}-\d\d-\d\d'
FIELDS={'open':'开盘','high':'最高','low':'最低','close':'收盘'}
UNITS={'亿':10**8,'M':10**6,'百万':10**6,'万':10000,'':1}


def daily(ws):
    candidates=[]
    for name in ws.files:
        if not name.lower().endswith('.csv'):continue
        data=list(csv.DictReader(ws.text(name).splitlines()))
        if not data:continue
        keys=data[0]
        def find(opts):return next((v for v in opts if v in keys),None)
        cols={k:find([k+'_adj','adj_'+k,'前复权'+cn,cn+'(前复权)',cn+'_前复权',k,cn]) for k,cn in FIELDS.items()}
        cols.update(volume=find(['volume_shares','volume','成交量(股)','成交量_股']),date=find(['日期','date']))
        if not all(cols.values()):continue
        rows=[{k:r[v] if k=='date' else D(r[v]) for k,v in cols.items()} for r in data]
        if all(a['date']<b['date'] for a,b in zip(rows,rows[1:])):
            candidates.append((name,rows))
    if len(candidates)==1:return candidates[0]
    return None,[]


def check_panel(c):
    key=c['id']
    name,rows=daily(Workspace(DATA/'tasks'/key/'workspace'))
    if not rows:return {}
    log=load(BASE/'states'/key/'log.json')
    out=dict(file=name,n=len(rows),first=rows[0]['date'],last=rows[-1]['date'],checks={})
    out['invalid_ohlcv']=[r['date'] for r in rows if not (0<r['low']<=min(r['open'],r['close'])
                                  <=max(r['open'],r['close'])<=r['high'] and r['volume']>=0)]
    def add(k,value,expected):
        out['checks'][k]=dict(observed=value,expected=str(expected),score=comparison('',expected,value))
    def volume(key,m,expected):
        if m:
            add(key,m[1].replace(',',''),expected/UNITS[m[2] or ''])
            out['checks'][key]['unit']=m[2] or '股'
    for e in log:
        s=' '.join(e.get('result',{}).get('after','').split())
        if e['call']['tool']=='drag':
            selection=re.search('框选区间(?:统计)?.{0,100}?('+DATE+') [~→—至] ('+DATE+')',s)
            if not selection:continue
            start,end=selection.groups()
            part=[r for r in rows if start<=r['date']<=end]
            if len(part)<2 or len(part)==len(rows) or part[0]['date']!=start or part[-1]['date']!=end:continue
            snippet=s[selection.end():][:410]
            out.update(sample=[start,end],excerpt=snippet,shot=e['result']['image'])
            for k,label,fn in [('high','最高',max),('low','最低',min)]:
                m=re.search(r'区间'+label+r'价?\s*([\d.]+)',snippet)
                if m:add(k,m[1],fn(r[k] for r in part))
            v=re.search(r'总成交量\s*([\d.,]+)\s*(百万|亿|万|M)?',snippet)
            volume('volume',v,sum(r['volume'] for r in part))
            peak=re.search(r'最大单日(?:成交)?量.{0,30}?('+DATE+')',snippet)
            if peak:
                maximum=max(r['volume'] for r in part)
                dates=[r['date'] for r in part if r['volume']==maximum]
                out['checks']['peak']=dict(observed=peak[1],expected=' / '.join(dates),score=int(peak[1] in dates))
        if e['call']['tool']=='hover' and '周线' in s:
            matches=list(re.finditer('('+DATE+')(?: [~至—] ('+DATE+'))?(?: 周（.{1,12}）)? 开(?:盘)? ([0-9.]+) (?:最高|高) ([0-9.]+) (?:最低|低) ([0-9.]+) 收(?:盘)? ([0-9.]+)',s))
            if not matches:continue
            m=matches[0]
            part=[r for r in rows if date.fromisoformat(r['date']).isocalendar()[:2]==date.fromisoformat(m[1]).isocalendar()[:2]]
            if not part:continue
            start,end=part[0]['date'],part[-1]['date']
            snippet=s[m.start():m.end()+145]
            out.update(sample=[start,end],excerpt=snippet,shot=e['result']['image'])
            if m[2]:
                out['checks']['week_range']=dict(observed=m[1]+' ~ '+m[2],expected=start+' ~ '+end,score=int((start,end)==(m[1],m[2])))
            for k,v,val in zip(FIELDS,m.groups()[2:],[part[0]['open'],max(r['high'] for r in part),min(r['low'] for r in part),part[-1]['close']]):
                add(k,v,val)
            volume('week_volume',re.search(r'(?:成交)?量 ([\d.,]+)\s*(百万|亿|万|M)?',snippet),sum(r['volume'] for r in part))
    return out


def adjustment(c,plan,ledger):
    """Match all dated closes at the precision recorded in the delivery."""
    from .series import series
    from .tools import compute
    ws=Workspace(DATA/'tasks'/c['id']/'workspace')
    name,rows=daily(ws)
    src=ledger.get('source')
    if not rows:
        tables=load(BASE/'tables'/c['id']/'facts.json')
        if src and tables and tables[0].get('first_close'):
            value=tables[0]['first_close']
            if tables[0]['first']==src['first']:
                expect=ledger['tests']['close0']['expected']
                return dict(file='DOM',checked=1,errors=[],first=dict(actual=value,expected=expect,score=comparison('',D(expect),value)))
        return {}
    selected=[r for r in rows if plan['start']<=r['date']<=plan['end']]
    if not selected:return {}
    stats=compute([{'date':r['date'],'close':str(r['close'])} for r in selected])
    out=dict(file=name,local={k:stats[k] for k in ['return_pct','drawdown_pct']},errors=[],checked=0)
    if not src:return out
    daily_values={r['date']:D(r['close'])*D(r.get('factor',1))/D(src['base'])
                  for meta,data in series(ws).values() if meta['path'] in src['files'] and meta['symbol'].split('.')[0]==plan['symbol'].split('.')[0]
                  for r in data if 'factor' in r}
    for row in selected:
        d=row['date']
        if d not in daily_values:continue
        v=daily_values[d]
        observed=str(row['close'])
        if comparison('',v,observed)==0:
            out['errors'].append(dict(date=d,observed=observed,expected=str(v)))
        out['checked']+=1
    return out
