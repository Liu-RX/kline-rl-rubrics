"""Check labelled indicators in captured hover text, keeping price bases distinct."""
import re
from kline.legacy.p0_market import OUT,read,save


def indicators(m,c):
    view=m['view']
    days=sorted(view)
    result=[]
    for stage,a in c['actions'].items():
        if stage not in ('initial','pan','zoom'):continue
        for t in a['hover']:
            d=t['day']
            if d not in view:continue
            text=re.sub(r'<[^>]+>','',t['tip']).replace('−','-')
            expected={k:v for k,v in view[d].items() if k in ('ma5','ma20')}
            i=days.index(d)
            if i:
                p=days[i-1]
                if m['rows'][p].get('f')==m['rows'][d].get('f'):
                    display=c['actions']['initial']['display']
                    unadjusted='昨收(不复权)' in text or re.search('昨收与涨跌幅按不复权|不复权收盘÷有效昨收',display)
                    expected['previous']=m['rows'][p]['c'] if unadjusted else view[p]['c']
                    expected['change']=100*(view[d]['c']/view[p]['c']-1)
            for k,pattern in [('previous',r'昨收(?:\(不复权\))?'),('change','涨跌幅'),('ma5','MA5'),('ma20','MA20')]:
                hit=re.search(pattern+r'[\s:：▲▼]*([+-]?\d+(?:\.\d+)?)',text,re.I)
                if not hit or k not in expected or (len(t['tip'])==240 and hit.end()>=len(text)-1):continue
                actual=float(hit[1])
                tol=.5*10**(-len(hit[1].partition('.')[2]))+1e-7
                result.append(dict(stage=stage,day=d,key=k,actual=actual,expected=round(expected[k],8),
                                   exceeds=abs(actual-expected[k])>tol))
    return result


if __name__=='__main__':
    for f in sorted((OUT/'checks').glob('kline_extra*.json')):
        c=read(f)
        c['actions']['initial']['display']=read(OUT/'browser'/f.name)['states']['initial']['text']
        rows=indicators(read(OUT/'market'/f.name),c)
        save(OUT/'indicators'/f.name,rows)
        flags=[x for x in rows if x['exceeds']]
        if flags:print(f.stem,len(flags),flags[0])
