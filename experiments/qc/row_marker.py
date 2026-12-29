"""Identify the source of a drawn body via one-row, same-direction interventions."""
import json,re,math
from .row_probe import bodies,open_page

def source(html):
    decoder=json.JSONDecoder()
    books=[]
    for m in re.finditer(r'\[\s*(?:\[\s*|\{\s*"(?:d|date)"\s*:\s*")"?20\d\d-\d\d-\d\d',html):
        try:
            data,end=decoder.raw_decode(html,m.start())
            if len(data)<8:continue
            rows={}
            for row in data:
                if isinstance(row,list):
                    date,o,h,l,c=range(5)
                else:
                    date,o,h,l,c=[next(j for j in pair if j in row) for pair in [('date','d'),('open','o'),('high','h'),('low','l'),('close','c')]]
                assert isinstance(row[date],str) and row[date] not in rows
                assert all(math.isfinite(row[t]) for t in (o,c,h,l))
                assert row[l]<=min(row[o],row[c])<=max(row[o],row[c])<=row[h]
                rows[row[date]]=(row,o,c)
            if list(rows)==sorted(rows):books.append((m.start(),end,data,rows))
        except (ValueError,TypeError,KeyError,IndexError,AssertionError,StopIteration):continue
    return books[0] if len(books)==1 else None

def mark(html,book,day):
    start,end,data,rows=book
    row,o,c=rows[day]
    old=row[c]
    try:
        row[c]=(row[o]+old)/2
        return html[:start]+json.dumps(data,ensure_ascii=False).replace('<','\\u003c')+html[end:]
    finally:row[c]=old

def locate(bars,other):
    if len(bars)!=len(other):return
    changed=[]
    for i,((x,y,w,h),(xx,yy,ww,hh)) in enumerate(zip(bars,other)):
        if abs(x-xx)>.35 or abs(w-ww)>.35:return
        if abs(h-hh)<.5 and abs(y-yy)<.5:continue
        if h<4 or abs(hh-h/2)>.8 or min(abs(y-yy),abs(y+h-yy-hh))>.8:return
        changed.append(i)
    if len(changed)==1:return changed[0]

def verify(browser,path,bars,samples):
    html=path.read_text(errors='replace')
    book=source(html)
    if not book:return []
    out=[]
    for s in sorted(samples,key=lambda s:-s['box'][3]):
        day=s['days'][1]
        if day not in book[3] or len(set(s['days']))!=1:continue
        p=open_page(browser,path,mark(html,book,day))
        try:idx=locate(bars,bodies(p))
        finally:p.context.close()
        if idx is not None:out.append(dict(hover=day,at=s['i'],drawn=idx,offset=idx-s['i']))
        if len(out)>=2:break
    return out

def confirm(rows):
    if len(rows)!=2 or len({r['hover'] for r in rows})!=2:return ''
    if len({r['at'] for r in rows})!=2:return ''
    if rows[0]['offset']!=rows[1]['offset'] or abs(rows[0]['offset'])!=1:return ''
    return '原图悬浮交易日与实际绘制位置错开一格。隔离副本逐次将所示日期实体高度减半，其他实体不变。'+'，'.join(
        f"第{r['at']+1}根悬浮为{r['hover']}，实际改变第{r['drawn']+1}根" for r in rows)
