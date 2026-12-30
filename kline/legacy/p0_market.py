"""Freeze comparable market inputs from actor tool responses only."""
import json, re, math, hashlib
from collections import Counter, defaultdict
from datetime import date
from kline.legacy.qc_replay import DATA, ROOT, read, save, queries
from kline.scoring.collect_kline_evidence import scope, adjustment_anchor, recompute, FIELDS, summarize_stats

OUT=ROOT/'evaluation/p0'
SYMBOLS=dict(zip('02 04 05 07 08 09 K01 K02 K03 K04 K08 K09 K10'.split(),
                 'MSFT.O NVDA.O WMT.O NKE.N AMZN.O TSLA.O 002739.SZ 600219.SH 688009.SH NEE.N 601216.SH 600498.SH 001389.SZ'.split()))


def load_actor(ws,symbol):
    rows=defaultdict(dict)
    dividends={}
    files={}
    conflicts=[]
    for f in sorted((ws/'tool_evidence').glob('*.json')):
        if not f.name.startswith(('ifind_query','web_read')):
            continue
        j=read(f)
        if not isinstance(j,dict) or j.get('errorcode',0)!=0:
            continue
        data=[]
        for tab in j.get('tables') or []:
            if tab.get('thscode')!=symbol: continue
            fields=tab.get('table') or {}
            keys={**FIELDS,**{'prev':k for k in fields if re.search('pre_?close|previous_close',k,re.I)}}
            for k,key in keys.items():
                for d,v in zip(tab.get('time') or [],fields.get(key) or []):
                    if type(v) in (float,int) and math.isfinite(v) and re.fullmatch(r'20\d\d-\d\d-\d\d',d):
                        data.append((d,k,v))
        key='us'+symbol.removesuffix('.O')+('.OQ' if symbol.endswith('.O') else '')
        text=j.get('text','')
        if isinstance(text,str) and '"'+key+'":' in text and 'gtimg.cn/' in j.get('resolved_url',''):
            if '"day":[' in text:
                for row in json.loads(text)['data'][key]['day']:
                    data.extend((row[0],k,float(v)) for k,v in zip('ochlv',row[1:6]))
            # Some web responses are paginated mid-array. Only decode complete events.
            for obj in re.findall(r'\{"FHcontent"[^{}]+\}',text):
                event=json.loads(obj)
                match=re.search(r'每股分配([\d.]+)美元',event['FHcontent'])
                if match and event.get('cqr'):
                    dividends[event['cqr']]=float(match[1])
                    files[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
        if data:
            files[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
        for d,k,v in data:
            date.fromisoformat(d)
            if k in rows[d] and rows[d][k]!=v:
                conflicts.append([d,k,rows[d][k],v])
            rows[d][k]=v
    return dict(rows=dict(rows),files=files,dividends=dividends,conflicts=conflicts)


def stats(rows):
    if not rows: return {}
    days=sorted(rows)
    ret,dd,pair=summarize_stats([(d,rows[d]['c']) for d in days])
    return dict(start=days[0],end=days[-1],n=len(days),ret=ret,dd=dd,pair=pair,
                o=rows[days[0]]['o'],c=rows[days[-1]]['c'],h=max(v['h'] for v in rows.values()),
                l=min(v['l'] for v in rows.values()),v=sum(v['v'] for v in rows.values()),
                peak_volume=max(days,key=lambda d:rows[d]['v']))


def prepare(q):
    qid=q['id']
    sym=SYMBOLS[qid.split('_')[-1]]
    actors={r['run_id']:load_actor(DATA/'tasks'/r['run_id']/'workspace',sym) for r in q['runs']}
    cells=defaultdict(Counter)
    for a in actors.values():
        for d,row in a['rows'].items():
            for k,v in row.items(): cells[d,k][v]+=1
    common=defaultdict(dict)
    disputed=[]
    for (d,k),votes in cells.items():
        v,n=votes.most_common(1)[0]
        if len(votes)>1: disputed.append([d,k,dict(votes)])
        if n>sum(votes.values())/2: common[d][k]=v
    start,end=scope(qid,q['query'],common)
    days=sorted(d for d,row in common.items() if start<=d<=end and set('ohlcv')<=row.keys()
                and min(cells[d,k][row[k]] for k in 'ohlcv')>=2)
    if not days: raise ValueError((sym,'no supported days'))
    anchor=adjustment_anchor(q['query'],end)
    adj='前复权' in q['query']
    save(OUT/'common'/f'{qid}.json',dict(symbol=sym,days=days,raw=common,disputed=disputed,anchor=anchor))
    for tid,a in actors.items():
        raw=a['rows']
        borrowed=[]
        missing=[d for d in days if not set('ohlcv')<=raw.get(d,{}).keys()]
        for d in days+[anchor]:
            for k in ('ohlcv' if d in days else '')+('f' if adj and not a['dividends'] else ''):
                if k not in raw.setdefault(d,{}) and k in common[d]:
                    raw[d][k]=common[d][k]
                    borrowed.append([d,k])
        if a['dividends']:
            factor=1.
            for d in sorted((d for d in raw if d<=anchor and 'c' in raw[d]),reverse=True):
                raw[d]['f']=factor
                if d in a['dividends']:
                    prev=max(x for x in raw if x<d and 'c' in raw[x])
                    factor*=1-a['dividends'][d]/raw[prev]['c']
        base=raw[anchor]['f'] if adj else 1
        series={}
        for d in sorted(raw):
            r=raw[d]
            if 'c' not in r or adj and 'f' not in r: continue
            scale=r['f']/base if adj else 1
            series[d]={k:r[k]*scale if k!='v' else r[k] for k in 'ohlcv' if k in r}
            for n in (5,20):
                if len(series)>=n:
                    series[d]['ma'+str(n)]=sum(x['c'] for x in list(series.values())[-n:])/n
        view={d:series[d] for d in days}
        summary=recompute(raw,qid,q['query'])
        a.update(symbol=sym,window=[start,end],missing=missing,borrowed=borrowed,view=view,
                 reference=summary,stats=stats(view),calendar_extra=sorted(d for d in raw if start<=d<=end and d not in days and 'c' in raw[d]))
        save(OUT/'market'/f'{tid}.json',a)
        if missing or a['conflicts'] or a['calendar_extra'] or borrowed:
            print(tid,len(missing),len(a['conflicts']),a['calendar_extra'][:3],len(borrowed))
    print(sym,len(days),len(disputed))


if __name__=='__main__':
    for q in queries(): prepare(q)
