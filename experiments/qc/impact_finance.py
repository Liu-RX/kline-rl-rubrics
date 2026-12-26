"""Reconcile visible quotes against an explicit, co-located CSV. Shadow only."""
from decimal import Decimal as D, ROUND_HALF_UP
import csv
import re


def reconcile(folder, query, text, tips, result):
    names = set(re.findall(r'[\w.-]+\.csv', query, re.ASCII|re.I))
    if len(names)!=1 or not re.search('附件|以.*为准',query) or not re.search('全部|完整',query):
        return
    path=folder/names.pop()
    if not path.is_file() or path.is_symlink() or path.stat().st_size>2000000:
        return
    with path.open(encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f))
    cols=['open','high','low','close']
    if not rows or not set(cols+['date']).issubset(rows[0]):
        return
    dates=[r['date'] for r in rows]
    if sorted(set(dates))!=dates:
        return
    adjusted='前复权' in query
    if adjusted:
        if 'factor' not in rows[0] or not re.search(r'当日因子\s*(?:除以|÷|/)\s*(?:末日|最后一天)因子',query):
            return
        factors=[D(r['factor'])/D(rows[-1]['factor']) for r in rows]
    elif '不复权' in query:
        factors=[D(1)]*len(rows)
    else:
        return
    if min(factors)<=0:
        return
    quote=[[D(r[c])*a for c in cols] for r,a in zip(rows,factors)]
    closes=[q[-1] for q in quote]
    if min(closes)<=0:
        return
    def fmt(v):
        return str(v.quantize(D('.01'),rounding=ROUND_HALF_UP))
    def issue(code,why,level='S0'):
        result['findings'].append(dict(code=code,level=level,why=why))
    audit=result['reconciliation']=dict(source=path.name,checked=0,errors=[],metrics={})
    units='volume_shares' in rows[0] and '成交量（股）' in query
    amounts=[]
    observations=[]
    for i,d in enumerate(dates):
        line=tips.get(d,'')
        values=[re.search(label+r'[：:\s]*([\d.]+)',line) for label in ['开(?:盘)?','最?高','最?低','收(?:盘)?']]
        if not all(values):
            continue
        audit['checked']+=1
        observations.append((i,[D(m[1]) for m in values]))
        for label,v,m in zip('开高低收',quote[i],values):
            if abs(v-D(m[1]))>D('.005'):
                audit['errors'].append(f'{d} {label}显示 {m[1]}，复算 {fmt(v)}')
        vol=re.search(r'成交量[：:\s]*([\d,.]+)\s*股',line)
        if units and vol and D(vol[1].replace(',',''))!=D(rows[i]['volume_shares']):
            amounts.append(f"{d} 显示 {vol[1]} 股，附件 {rows[i]['volume_shares']} 股")
    if audit['errors']:
        reason=''
        if adjusted and len(observations)==len(rows):
            def fits(weights):
                return all(abs(D(rows[i][col])*weights[i]-v)<=D('.005')
                           for i,values in observations for col,v in zip(cols,values))
            if fits([1/a for a in factors]):
                reason='全部读数吻合倒数因子。'
            elif fits([factors[0]]+factors[:-1]):
                reason='全部读数吻合前一交易日因子。'
        issue('ohlc',reason+f"逐日对账有 {len(audit['errors'])} 个价格不符，"+audit['errors'][0])
    if amounts:
        issue('shares',f'成交量不符 {len(amounts)} 日，'+amounts[0])
    def metric(key,label,v,percent=False):
        m=re.search(label+r'(?:（[^）]{1,8}）)?[：:\s]*([+-]?[\d.]+)'+('%' if percent else ''),text)
        if not m:
            return
        got=D(m[1])
        if key=='drawdown':
            got=abs(got)
        audit['metrics'][key]=[str(got),fmt(v)]
        if abs(got-v)>D('.005'):
            detail=''
            if key.startswith('ma') and len(rows)>int(key[2:]):
                length=int(key[2:])
                if abs(sum(closes[-length-1:-1])/length-got)<=D('.005'):
                    detail='与截至前一交易日的窗口吻合。'
            issue(key,detail+f'{m[0].splitlines()[0]} 显示 {got}，复算 {fmt(v)}'+('（百分数）' if percent else ''))
    for window in re.findall(r'(?:末日|最后一天)(?:的)?(?:MA)?(\d+)(?:日均线|均线|\b)',query,re.I):
        n=int(window)
        if 1<=n<=len(rows):
            metric('ma'+window,r'(?:末日|最后一天)\s*(?:MA'+window+'|'+window+'日均线)',sum(closes[-n:])/n)
    if '首尾收盘' in query:
        metric('return','(?:区间)?涨跌幅',(closes[-1]/closes[0]-1)*100,True)
    if re.search('按收盘.{0,6}最大回撤',query):
        peak=closes[0]
        dd=D(0)
        for c in closes:
            peak=max(peak,c)
            dd=max(dd,1-c/peak)
        metric('drawdown','最大回撤',dd*100,True)
    if '最低价' in query:
        metric('low','最低价',min(q[2] for q in quote))
    if '最高价' in query:
        high=max(q[1] for q in quote)
        metric('high','最高价',high)
        m=re.search(r'最高价(?:（[^）]{1,8}）)?[：:\s]*[\d.]+\s+(\d{4}-\d\d-\d\d)',text)
        valid=[d for d,q in zip(dates,quote) if q[1]==high]
        if m and m[1] not in valid:
            issue('high_date',f'最高价日期显示 {m[1]}，复算 {valid[0]}','S1')
