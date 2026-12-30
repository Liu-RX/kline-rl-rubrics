"""Compare all delivered dates and observable browser states with frozen inputs."""
import csv, io, json, re, hashlib, math
from collections import Counter
from kline.legacy.p0_actions import observe
from kline.legacy.p0_market import OUT, DATA, stats, read, save, queries

DATE=r'20\d\d-\d\d-\d\d'
KEYS='ohlcv'


def csvrows(text,mode=None):
    rows=list(csv.reader(io.StringIO(text.lstrip('\ufeff'))))
    header=rows[0]
    bad=sum(len(r)!=len(header) for r in rows[1:] if r)
    cols={}
    daycol=next((i for i,x in enumerate(header) if x.lower() in ('date','日期','交易日')),0)
    for i,label in enumerate(header):
        s=label.lower()
        if re.search('差值|diff|昨|另一|prev|涨跌|ratio|量比',s): continue
        for k,word in zip(KEYS,['open|开盘','high|最高','low|最低','close|收盘','vol|成交量']):
            if re.search(word,s):
                basis='raw' if re.search('raw|原始|未复权|不复权',s) else 'adj' if re.search('adj|前复权',s) else 'default'
                cols[basis,k]=i
    out=[]
    for r in rows[1:]:
        if not r or len(r)!=len(header): continue
        basis=mode or ('raw' if r[1]=='raw' else 'adj')
        row={}
        for k in KEYS:
            index=cols.get(('default',k)) if mode else cols.get((basis,k))
            if index is None: index=cols.get(('default',k))
            if index is not None: row[k]=r[index].replace(',','')
        out.append((r[daycol],row))
    return out,bad


def htmlrows(text):
    candidates=[]
    objects=[]
    for block in re.findall(r'\{[^{}]{0,2500}?'+DATE+r'[^{}]{0,2500}?\}',text):
        block=re.sub(r'([,{]\s*)(\w+)\s*:',r'\1"\2":',block)
        try: obj=json.loads(block)
        except ValueError: continue
        d=obj.get('date',obj.get('d'))
        if not isinstance(d,str):continue
        x={k.lower():v for k,v in obj.items() if type(v) in (float,int)}
        row={}
        for k,name in zip('ohlcv',['open','high','low','close','volume']):
            for key in ([k,name,'vol','shares','hands','lots'] if k=='v' else ['a'+k,'a'+name,'a_'+name,'adj'+k,'adj_'+name,k,name]):
                if key in x:
                    row[k]=x[key]*(100 if key in ('hands','lots') else 1)
                    break
        for k in ('ma5','ma20'):
            if k in x: row[k]=x[k]
        if 'cum' in x and all('r'+k in x for k in 'ohlc'):
            row.update({k:x['r'+k] for k in 'ohlc'})
        if all(k in row for k in KEYS): objects.append((d,row))
    candidates.append(objects)
    for pat in [r'\[\s*"('+DATE+r')"\s*,\s*([\d.,\s]+)\]',r'<title>('+DATE+r') O:([\d.]+ H:[\d.]+ L:[\d.]+ C:[\d.]+ .*?Vol:[\d.]+)</title>']:
        rows=[]
        for d,s in re.findall(pat,text):
            vals=re.findall(r'\d+(?:\.\d+)?',s)
            if len(vals)>=5:rows.append((d,dict(zip(KEYS,vals[:4]+[vals[-1] if 'Vol:' in s else vals[4]]))))
        candidates.append(rows)
    columns={k:json.loads(v) for k,v in re.findall(r'\b(dates|open|high|low|close|vol|[ohlcv])"?:\s*(\[[\d.,\s"-]+\])',text)}
    for keys in ['dates open high low close vol','dates o h l c v']:
        if set(keys.split())<=columns.keys():
            candidates.append([(d,dict(zip(KEYS,v))) for d,*v in zip(*(columns[k] for k in keys.split()))])
    table=[]
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>',text,re.S):
        cells=re.findall(r'<td[^>]*>([^<]+)</td>',tr)
        if len(cells)>=7 and re.fullmatch(DATE,cells[0]):
            table.append((cells[0],dict(zip(KEYS,cells[1:5]+[cells[6].replace(',','')]))))
    if table and not any(candidates): candidates.append(table)
    if objects:
        # Embedded weekly aggregates or event windows can repeat daily dates.
        groups=[[]]
        for item in objects:
            if groups[-1] and item[0]<=groups[-1][-1][0]:groups.append([])
            groups[-1].append(item)
        if len(groups)>1 and max(map(len,groups))>=20:
            candidates[0]=max(groups,key=len)
    return candidates[0] if len(candidates[0])>=30 else max(candidates,key=len)


def compare(rows,view):
    diffs=[]
    days=[d for d,_ in rows if min(view)<=d<=max(view)]
    counts=Counter(days)
    fields=Counter()
    for d,row in rows:
        if d not in view:continue
        for k,val in row.items():
            if k not in view[d]:continue
            try: val=float(val)
            except ValueError: val=float('nan')
            expected=view[d][k]
            fields[k]+=1
            if not math.isfinite(val) or abs(val-expected)>(.00001 if k=='v' else .005001):
                diffs.append([d,k,str(val),round(expected,7)])
    return dict(n=len(days),missing=sorted(set(view)-set(days)),extra=sorted(set(days)-set(view)),
                duplicate=[d for d,n in counts.items() if n>1],fields=dict(fields),
                mismatches=len(diffs),examples=diffs[:5])


def check(q,run):
    tid=run['run_id']
    ws=DATA/'tasks'/tid/'workspace'
    m=read(OUT/'market'/(tid+'.json'))
    view=m['view']
    raw={d:m['rows'][d] for d in view}
    html=ws/run['pages'][0]
    browser=read(OUT/'browser'/(tid+'.json'))
    assert browser['sha256']==hashlib.sha256(html.read_bytes()).hexdigest()
    states=browser['states']
    rows=htmlrows(html.read_text('utf-8-sig'))
    files={html.name:compare(rows,view)}
    for path in ws.rglob('*.csv'):
        if re.search('weekly|monthly|quarantine|isolated|raw_original|raw_daily|dl_|raw_original',path.name,re.I):continue
        text='\n'.join(line for line in path.read_text('utf-8-sig').splitlines() if not line.startswith('#'))
        rows,bad=csvrows(text)
        if rows:
            files[path.relative_to(ws).as_posix()]=dict(compare(rows,raw if rows and text.splitlines()[1].split(',')[1]=='raw' else view),bad=bad)
    result=dict(symbol=m['symbol'],n=len(view),missing=m['missing'],extra=m['calendar_extra'],
                borrowed=m['borrowed'],files=files,stats=m['stats'],actions={})
    for name,state in states.items():
        if name=='brush':
            result['brush']=[]
            for b in state:
                if not b.get('selected_dates'):continue
                start,end=b['selected_dates']
                result['brush'].append(dict(actual=b['displayed'],expected=stats({d:v for d,v in view.items() if start<=d<=end})))
            continue
        if not isinstance(state,dict):continue
        initial_raw='原始' in states and name in ('initial','zoom','pan') and states['initial']['text']==states['原始']['text']
        values=raw if name=='原始' or initial_raw else view
        action={}
        if 'csv' in state:
            rows,bad=csvrows(state['csv'],'raw' if name=='原始' else 'adj')
            action['export']=dict(compare(rows,values),bad=bad)
        if name.startswith('2026-'):
            values={d:v for d,v in view.items() if d.startswith(name)}
        action.update(observe(name,state,values,raw))
        result['actions'][name]=action
    save(OUT/'checks'/(tid+'.json'),result)
    return result


if __name__=='__main__':
    for q in queries():
        for r in q['runs']:
            check(q,r)
