import re
from datetime import date
from kline.legacy.p0_market import stats


def observe(name,state,values,raw):
    summary=stats(values)
    out={'expected':summary,'hover':[]}
    text=state['text'].replace('−','-')
    if name not in ('pan','zoom','reset'):
        out['metrics']={}
        for key in ('ret','dd','h','l'):
            target=summary[key]
            matches=re.findall(r'(?<![\d.])[-+]?\d+\.\d+(?:\s*%)?',text[:950])
            hits=[v for v in matches if ('%' in v)==(key in ('ret','dd')) and
                  abs((abs if key=='dd' else float)(float(v.strip('%')))-target)<=.005001]
            out['metrics'][key]=hits[:1]
        out['display']=text[:640]
    for pos,tips in state.get('tips',[]):
        if not tips:continue
        tip=tips[0][0]
        dates=re.findall(r'20\d\d-\d\d-\d\d',tip)
        if not dates:continue
        d=dates[0]
        if d not in values:
            out['hover'].append(dict(day=d,outside=True,tip=tip[:180]))
            continue
        expected=values[d]
        diff=[]
        if name=='周线':
            week=date.fromisoformat(d).isocalendar()[:2]
            expected=stats({x:y for x,y in values.items() if date.fromisoformat(x).isocalendar()[:2]==week})
            span=re.search(r'(20\d\d-\d\d-\d\d)\s*[~～至→]\s*(20\d\d-\d\d-\d\d)',tip)
            if span and list(span.groups())!=[expected['start'],expected['end']]:
                diff.append(['range',list(span.groups()),[expected['start'],expected['end']]])
        checked={}
        for k,label in zip('ohlcv',['开盘?','最高(?:价)?|高','最低(?:价)?|低','收盘?','成交量|量']):
            pat=r'(?:^|[\s|｜])(?:'+label+r')(?:价)?[：:\s$]*([\d,]+(?:\.\d+)?)\s*(百万|万|亿|M|B|K)?\s*(股|手)?'
            m=re.search(pat,tip)
            if not m:continue
            unit={'百万':1e6,'万':1e4,'亿':1e8,'M':1e6,'B':1e9,'K':1e3}.get(m[2],1)*(100 if m[3]=='手' else 1)
            value=float(m[1].replace(',',''))*unit
            checked[k]=value
            tol=unit*.5*10**(-len(m[1].partition('.')[2]))+1e-6
            if abs(value-expected[k])>tol:diff.append([k,value,round(expected[k],6)])
        out['hover'].append(dict(day=d,checked=checked,diff=diff,tip=tip[:240]))
    return out
