"""Read numeric series only from manifest-verified actor artifacts. No external truth claims."""
import csv,json,re
from .jinrong import BASE,sha,stream,save


def files():
    for split in ['dev','holdout']:
        for q in json.loads((BASE/(split+'.json')).read_text()):
            home=next(p.parent for p in (BASE/'private').glob('*/query.txt')
                      if p.read_text().strip()==q['query'])
            for row in json.loads((home/'manifest.json').read_text()):
                name=row['source_path']
                if not (name.startswith('workspace/') and name.lower().endswith(('.json','.csv'))
                        and row['bytes']<1000000):
                    continue
                src=row['exported_path']
                if not src.startswith('samples/'+home.name+'/artifacts/') or '..' in src.split('/'):
                    raise ValueError(src)
                dest=home/'tables'/(row['sha256']+name[-4:])
                yield q,row,dest


def acquire():
    paths={r['exported_path']:p for _,r,p in files() if not p.exists()}
    if paths:
        stream(paths)
    for _,r,p in files():
        if sha(p.read_bytes())!=r['sha256']:
            raise ValueError('table hash mismatch')


def parse(q,p):
    """Accept only aligned dated OHLC rows. Never assume a unit for unnamed volume."""
    from decimal import Decimal as D
    ticker=re.search(r'(?<!\d)\d{6}(?!\d)',q['query'])
    count=re.search(r'(\d+)\s*个?交易日',q['query'])
    if not ticker:
        return []
    symbol=ticker[0]
    if p.suffix=='.csv':
        with p.open(encoding='utf-8-sig') as f:
            raw=list(csv.DictReader(f))
    else:
        raw=json.loads(p.read_text(encoding='utf-8-sig'))
        if isinstance(raw,str):
            raw=json.loads(raw)
        if isinstance(raw,dict):
            stock=raw.get('stock')
            if isinstance(stock,dict) and symbol in str(stock.get('code')):
                raw=stock.get('bars',[])
            elif isinstance(raw.get('data'),dict):
                data=raw['data']
                rows=next((v['qfqday'] for k,v in data.items() if k.endswith(symbol)
                           and isinstance(v,dict) and 'qfqday' in v),[])
                raw=[dict(zip(['date','open','close','high','low'],r)) for r in rows]
                if count:
                    raw=raw[-int(count[1]):]
                elif '今年' in q['query'] and raw:
                    raw=[r for r in raw if r['date'][:4]==raw[-1]['date'][:4]]
                else:
                    return []
    if not isinstance(raw,list) or not raw or (count and len(raw)!=int(count[1])):
        return []
    rows=[]
    for x in raw:
        if not isinstance(x,dict):
            return []
        row={k:x.get(k,x.get(alias)) for k,alias in zip(['date','open','high','low','close','prev_close'],
                                                           ['日期','开盘','最高','最低','收盘','前收'])}
        if not re.fullmatch(r'\d{4}-\d\d-\d\d',str(row['date'])):
            return []
        o,h,l,c=[D(str(row[k])) for k in ('open','high','low','close')]
        if not 0<l<=min(o,c)<=max(o,c)<=h or (rows and rows[-1]['date']>=row['date']):
            return []
        for field,ratio in [('成交量(股)',1),('volume_lots',100),('vol_lots',100),('volume_hand',100),
                            ('成交量(手)',100),('成交量(万手)',1000000)]:
            if x.get(field) is not None:
                row['volume']=str(D(str(x[field]))*ratio)
                break
        rows.append(row)
    return rows


def prepare():
    from decimal import InvalidOperation
    acquire()
    candidates={}
    for q,r,p in files():
        try:
            rows=parse(q,p)
        except (ValueError,KeyError,InvalidOperation,TypeError,UnicodeError):
            continue
        if rows:
            candidates.setdefault(q['id'],[]).append((rows,r['sha256']))
    for key,choices in candidates.items():
        dest=BASE/'blind'/key
        if not dest.exists():
            continue
        if len({tuple((r['date'],float(r['close'])) for r in a) for a,_ in choices})>1:
            print(key,'series conflict')
            continue
        rows,source=max(choices,key=lambda x:('volume' in x[0][0],bool(x[0][0].get('prev_close'))))
        with (dest/'market.csv').open('w') as f:
            w=csv.DictWriter(f,fieldnames=['date','open','high','low','close','prev_close','volume'])
            w.writeheader()
            w.writerows(rows)
        save(dest/'market.meta.json',dict(origin='actor_workspace',source_sha256=source,
                                         n=len(rows),first=rows[0]['date'],last=rows[-1]['date']))
        print(key,len(rows),rows[0]['date'],rows[-1]['date'])


if __name__=='__main__':
    prepare()
