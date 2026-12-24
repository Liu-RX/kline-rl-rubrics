"""Paired experiment. Only B is an input to the score merge. References are reporting-only."""
from copy import deepcopy
from decimal import Decimal as D
from statistics import mean
from .challenge import BASE,OUT,load,write,re
from .rulings import judge
from .metrics import read

def hover_errors(data,markets):
    for _,text in data.get('weekly',[]):
        dates=re.findall(r'\d{4}-\d\d-\d\d',text)
        m=re.search(r'交易日\s*(\d+)\s*天',text)
        if m and int(m[1])>1 and len(dates)>=2 and dates[0]==dates[1]:
            return f'周浮窗起止均为 {dates[0]}，同时显示 {m[1]} 个交易日'
    if len(markets)!=1:return
    rows=markets[0]['rows']
    changes={}
    for a,b in zip(rows,rows[1:]):
        if a.get('factor')!=b.get('factor') or D(a['close'])<=0:continue
        changes[b['date']]=(D(b['close'])/D(a['close'])-1)*100
    errors={}
    for _,text in data.get('daily',[]):
        m=re.search(r'(\d{4}-\d\d-\d\d).*?涨跌幅[\s▲▼:：]*([+−-]?\d+\.\d+)%',text,re.S)
        if not m or m[1] not in changes:continue
        seen=D(m[2].replace('−','-'))
        if abs(changes[m[1]]-seen)>max(D('.01'),D(1).scaleb(seen.as_tuple().exponent)):
            errors[m[1]]=f'{m[1]} 浮窗 {seen}%，同口径逐日收盘复算 {changes[m[1]]:.5f}%'
    if len(errors)>=2:return '，'.join(list(errors.values())[:2])+f' 等 {len(errors)} 日'

def interactions(case,terms):
    folder=BASE/case.name
    actions=load(folder/'actions.json')
    data=load(folder/'limits.json')
    market=case/'submission/market.json'
    query=load(case/'criteria.json')['query']
    markets=[t for t in load(market) if t['symbol'].split('.')[0] in query] if market.exists() else []
    hover=hover_errors(data,markets)
    out={}
    def fail(i,why,src):
        out[i]=dict(id=i,score=0,why=why,source=src)
    for i,t in terms.items():
        if '悬停' in t and '浮窗' in t and hover and ('涨跌幅' in t or '周线' in t and '周浮窗' in hover):
            fail(i,hover,'limits.json')
        if '导出功能' in t:
            for action in actions:
                csv=action.get('csv',{})
                if csv.get('broken'):
                    fail(i,f"下载表头 {csv['columns']} 列，{csv['broken']} 行宽度不一致",'actions.json')
        if '缩放' in t and '绘制' in t and data:
            counts=[data[k]['pixels'] for k in ('before','panned','beyond','again')]
            if all(a and None not in a for a in counts) and min(map(sum,counts[:2]))>0 and not any(map(sum,counts[2:])):
                fail(i,f'缩放平移后继续缩小再放大，画布红绿像素数 {counts}，图元消失未恢复','beyond.png')
    return out

def stages(case):
    folder=BASE/case.name
    spec=load(case/'criteria.json')
    terms={i['id']:i['statement'] for i in spec['items'] if not i['visual']}
    review=load(folder/'review.json')
    confirmed=load(folder/'confirmed.json')
    assert confirmed['digest']==review['digest']
    rows=deepcopy(read('B',case.name)['rows'])
    def apply(name,events):
        for i,r in events.items():
            assert i in terms and r['score'] in [0,1]
            rows[i-1]=dict(rows[i-1],**r,stage=name)
        result=dict(rows=deepcopy(rows),score=mean(r['score'] for r in rows))
        write(folder/(name+'.json'),result)
        return result
    # A candle's direction needs measured OHLC and its corresponding rendered color.
    f={r['id']:dict(r,score=0,source='confirmed.json') for r in confirmed['confirmed']
       if not re.search('着色|颜色|阳线红',terms[r['id']])}
    if (folder/'paint.json').exists():
        for r in load(folder/'paint.json')['findings']:
            f[r['id']]=dict(r,score=0,source='paint.json')
    first=apply('F',f)
    rulings=judge(case,spec,review)
    write(folder/'ledger.json',list(rulings.values()))
    second=apply('G',rulings)
    actions=interactions(case,terms)
    write(folder/'verified-actions.json',list(actions.values()))
    third=apply('H',actions)
    scope={}
    page=load(folder/'initial.json')['page']
    for x in load(folder/'surface.json')['items']:
        i=x['id']
        if (x['status']=='implicit' and re.search('页面|图上',terms[i])
            and re.search('明确(?:判定|判断|指出|说明|写出|给出)',terms[i])
            and len(page)<=4000 and x.get('quote') and x['quote'].replace('−','-') in page.replace('−','-')):
            scope[i]=dict(id=i,score=0,source='surface.json',why=x['reason']+' 原文 '+x['quote'])
    return first,second,third,apply('I',scope)

if __name__=='__main__':
    for case in sorted((OUT/'B').glob('k*')):stages(case)
