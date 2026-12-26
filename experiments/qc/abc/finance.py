"""Source is the frozen local iFinD attachment, not an actor's claimed results."""
from .run import ROOT,OUT,save
from pathlib import Path
from decimal import Decimal as D, ROUND_HALF_UP
import json,csv,io,hashlib
def getraw():
    files=(ROOT.parent/'pangu_stage2_kline_delivery_20261208/tasks/kline_01__r01/workspace/tool_evidence').glob('ifind_query*.json')
    for f in files:
        for t in json.loads(f.read_text(),parse_float=D).get('tables',[]):
            if t['thscode']!='AAPL.O' or 'time' not in t:continue
            keys='open_price high_price low close_price vol af'.split()
            rows=[[day]+[t['table'][f'ths_{a}_stock'][i] for a in keys] for i,day in enumerate(t['time']) if 18<=i<38]
            assert len(rows)==20 and len(set(r[-1] for r in rows))==2
            return rows,hashlib.sha256(f.read_bytes()).hexdigest()
    raise FileNotFoundError('missing frozen series')
def build(rows,kind):
    values=[]
    for i,(day,o,h,l,c,v,factor) in enumerate(rows):
        ratio=factor/rows[-1][-1]
        if kind=='inverse':ratio=1/ratio
        if kind=='exday' and factor!=rows[i-1][-1] and i>0:ratio=rows[i-1][-1]/rows[-1][-1]
        values.append([day,*[x*ratio for x in (o,h,l,c)],int(v)//(100 if kind=='volume' else 1)])
    cs=[r[4] for r in values]
    hi=max(values,key=lambda x:x[2])
    peak=values[values.index(hi)+1][0] if kind=='peak' else hi[0]
    ret=100*(cs[-1]/cs[int(kind=='return')]-1)
    dd=max((1-c/max(cs[:i+1]))*100 for i,c in enumerate(cs))
    if kind=='dd':dd=dd+5
    ma=sum(cs[-6:-1] if kind=='ma' else cs[-5:])/5
    fmt=lambda x:str(x.quantize(D('.01'),rounding=ROUND_HALF_UP))
    vals=[fmt(hi[2]),peak,fmt(ret),fmt(dd),fmt(ma)]
    table=[[d,*map(fmt,(o,h,l,c)),v] for d,o,h,l,c,v in values]
    html=Path(__file__).with_name('finance.html').read_text().replace('SERIES',json.dumps(table))
    for tok,s in zip(['HIGHEST','PEAKDAY','GAIN','DRAWDOWN','MOVING'],vals):html=html.replace(tok,s)
    return html,dict(cards=vals,series=table)

def financial():
    rows,sha=getraw()
    buf=io.StringIO();w=csv.writer(buf,lineterminator='\n')
    w.writerow(['date','open','high','low','close','volume_shares','factor'])
    w.writerows(rows)
    cases=[('base','OK','按原始底稿复算'),('inverse','S0','复权方向反转'),('exday','S0','变更日错用前一日因子'),
           ('dd','S0','最大回撤偏差 5 个百分点'),('return','S0','收益率起始日错位'),('ma','S0','MA5 窗口提前一天'),
           ('peak','S1','最高价日期晚一天'),('volume','S0','股数缩小 100 倍')]
    truth={'sha256':sha}
    for kind,level,title in cases:
        html,series=build(rows,kind)
        truth[title]=series
        yield 'a',level,title,html,buf.getvalue()
    save(OUT/'truth.json',truth)
