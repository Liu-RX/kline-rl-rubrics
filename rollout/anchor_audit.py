"""Post-run diagnostic only. Never modify the frozen treatment."""
from decimal import Decimal as D, InvalidOperation
from tempfile import TemporaryDirectory
from pathlib import Path
from .experiment import OUT,DATA,load,write
from .financial import calculate
from v2.workspace import Workspace


def factor_at(ws,symbol,day):
    found=set()
    for name,p in ws.files.items():
        if p.suffix!='.json' or p.stat().st_size>12000000:continue
        try:doc=load(p)
        except (UnicodeError,ValueError):continue
        if not isinstance(doc,dict) or not isinstance(doc.get('tables'),list):continue
        for t in doc['tables']:
            try:
                if t['thscode']!=symbol or t['time'].count(day)!=1:continue
                values=t['table']['ths_af_stock']
                if len(values)!=len(t['time']):continue
                v=D(str(values[t['time'].index(day)]))
                if v.is_finite() and v>0:found.add(v)
            except (TypeError,KeyError,AttributeError,InvalidOperation):continue
    if len(found)==1:return str(found.pop())


def diagnose(case):
    old=load(case/'recomputed.json')
    if 'raw' not in old:return dict(note=old['note'])
    if not old.get('warning'):return
    query=load(case/'criteria.json')['query']
    market=load(case/'submission/market.json')
    ws=Workspace(DATA/'tasks'/case.name/'workspace')
    for symbol in sorted({t['symbol'] for t in market}):
        factor=factor_at(ws,symbol,old['anchor'])
        if factor:
            market.append(dict(symbol=symbol,rows=[dict(date=old['anchor'],factor=factor)]))
    with TemporaryDirectory() as tmp:
        folder=Path(tmp)/'submission'
        folder.mkdir()
        write(folder/'market.json',market)
        new=calculate(Path(tmp),query)
        return {k:v for k,v in new.items() if k in ('note','warning','base_factor','first_ma20','truncated','delta')}


if __name__=='__main__':
    write(OUT/'anchor_audit.json',{p.parent.name:v for p in (OUT/'C').glob('*/recomputed.json') if (v:=diagnose(p.parent))})
