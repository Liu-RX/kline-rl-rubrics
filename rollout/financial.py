"""Same-delivery decimal checks, without sibling or historical information."""
import csv,json,re
from datetime import date
from decimal import Decimal as D
from v2.ledger import comparison
from v2.tools import compute

DATES=r'(\d{4})[-年](\d{1,2})[-月](\d{1,2})日?'
def window(query):
    dates=[date(*map(int,t)).isoformat() for t in re.findall(DATES,query)]
    if len(dates)<2:
        m=re.search(r'[至到](\d{1,2})月(\d{1,2})日',query)
        if not dates or not m:raise ValueError('unknown window')
        dates.append(date(int(dates[0][:4]),*map(int,m.groups())).isoformat())
    base=dates[1]
    for m in re.finditer(DATES,query):
        if re.match('为基准',query[m.end():]):base=date(*map(int,m.groups())).isoformat()
    return dates[0],dates[1],base


def reconcile(folder,raw,adj):
    reports=[]
    for path in folder.rglob('*.csv'):
        table=list(csv.DictReader(path.read_text(encoding='utf-8-sig').splitlines()))
        if not table:continue
        fields=table[0]
        dc=next((s for s in ('date','日期') if s in fields),None)
        if not dc:continue
        errors=[]
        checked=0
        scale=[]
        for r in table:
            d=r[dc]
            if d not in raw:continue
            ratios=[]
            for key,cn in zip(('open','high','low','close','volume'),('开盘','最高','最低','收盘','成交量')):
                for mode,data in [('raw',raw),('adj',adj)]:
                    if d not in data or key not in data[d]:continue
                    prefix='前复权' if mode=='adj' else '原始'
                    cols=[key+'_'+mode,mode+'_'+key,prefix+cn,cn+'_'+prefix,cn+'('+prefix+')']
                    if mode=='raw':
                        cols.extend([cn+'(未复权)'])
                        if key=='volume':cols.extend(['volume_shares','volume','成交量(股)','成交量_股'])
                    col=next((s for s in cols if s in fields),None)
                    if not col:continue
                    seen=(r[col] or '').replace(',','')
                    correct=comparison(key,D(data[d][key]),seen)
                    if correct is None:continue
                    checked+=1
                    if mode=='adj' and key!='volume' and D(data[d][key])>0 and not correct:
                        ratios.append(D(seen)/D(data[d][key]))
                        if key=='close':closing=(seen,data[d][key])
                    if not correct:errors.append([d,col,seen,data[d][key]])
            if len(ratios)==4 and max(ratios)-min(ratios)<D('0.0002') and abs(sum(ratios)/4-1)>D('0.0005'):
                scale.append(dict(date=d,actual=closing[0],expected=closing[1]))
        reports.append(dict(file=path.name,rows=len(table),checked_fields=checked,errors=len(errors),
                            scale_errors=scale[:3],examples=errors[:4],unique_sorted=[r[dc] for r in table]==sorted(set(r[dc] for r in table))))
    return reports


def calculate(case,query,extra=()):
    root=case/'submission'
    try:begin,end,anchor=window(query)
    except ValueError:
        return dict(note='无法确定唯一绝对日期窗口，未执行标准金融复算，不能据此判定对错')
    tables=json.loads((root/'market.json').read_text()) if (root/'market.json').exists() else []
    tables.extend(extra)
    tables=[t for t in tables if re.search(r'(?<![A-Z0-9])'+re.escape(t['symbol'].split('.')[0])+r'(?![A-Z0-9])',query,re.I)]
    data={}
    for table in tables:
        for r in table['rows']:
            if len(r)<3 and not (r.get("factor") and r["date"]==anchor and anchor>end):continue
            prev=data.setdefault(r['date'],{})
            for k,v in r.items():
                if k in prev and k!='date' and D(prev[k])!=D(v):return dict(note='同日行情冲突，须检查原表口径')
                prev[k]=v
    days=sorted(d for d in data if begin<=d<=end)
    if len(days)<2:return dict(note='缺同标的独立行情，请仅就交付内一致性判断')
    out=dict(window=[begin,end],note='只取本份底稿。量额按股、元或美元假设，须核单位；CSV只核对可明确识别的列，未覆盖列仍需核验。')
    raw={d:data[d] for d in days}
    facts=compute(list(raw.values()))
    out['raw']=facts
    if 'VWAP' in query.upper() and facts.get('vwap'):
        delta=D(facts['vwap'])-D(facts['last']['close'])
        out.update(vwap_minus_close=delta,deviation_pct=delta*100/D(facts['last']['close']))
    adj={}
    if '前复权' in query:
        base=D(data.get(anchor,{}).get('factor','0'))
        out['anchor']=anchor
        if not base or not all('factor' in raw[d] for d in days):
            out['warning']='缺基准或区间因子，不用其他基准的绝对值代替'
        else:
            def adjust(row):
                return {k:str(D(v)*D(row['factor'])/base) if k in ('open','close','low','high') else v for k,v in row.items()}
            adj={d:adjust(data[d]) for d in days}
            out.update(adjusted=compute(list(adj.values())),base_factor=base,
                       changes=[d for prev,d in zip(days,days[1:]) if D(raw[prev]['factor'])!=D(raw[d]['factor'])])
            history=[adjust(data[d]) for d in sorted(data) if d<=days[0] and 'factor' in data[d]]
            if len(history)>=20:
                ma=sum(D(r['close']) for r in history[-20:])/20
                first=D(adj[days[0]]['close'])
                out.update(warmup=len(history)-1,first_ma20=ma,truncated=first,delta=first-ma)
    out['csv']=reconcile(root,raw,adj)
    return json.loads(json.dumps(out,default=str))
