"""Locked baseline, paired product variants. No labels in the archive judge's workspace."""
import base64,csv,gzip,hashlib,json,sys,random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import eight_run as run
from .human_pairs import STORE
from .crossover import HOME,read,save,ROOT

OUT=HOME/'severity01'
BASE='0908baa'
REAL=('ac441370c9fe30ff603d','1f8a0c288ca492a80bce','565229b2752452ae6e35')
def tasks():
    result={}
    start='根据附件 quotes.csv 中虚构证券的完整教学数据制作本地可打开的交互式日K线网页，数据以附件为准，不用联网。'
    end='请画出全部日期的蜡烛和成交量，提供价格轴和日期刻度；鼠标悬停查看当天日期和开高低收，滚轮放大后能左右拖动浏览不同日期。'
    for k,name,field in [('d1','云帆','请展示全区间最高价和所在日期。'),('t1','松林','请展示全区间最低价和所在日期。'),('t2','月湾','请展示全区间最高价和所在日期。')]:
        result[k]=start+name+'，按 CSV 的原始价格、不复权，价格单位元，成交量单位股。'+end+field
    with (ROOT.parent/'K线单页候选.csv').open(encoding='utf-8-sig') as f:
        inv={r['id']:r for r in csv.DictReader(f)}
    files=dict(json.loads(l) for l in (STORE/'index.jsonl').read_text().splitlines())
    for i,suffix in enumerate(REAL):
        k='r'+str(i)
        tid='TR-finpass261026-'+suffix
        row=inv[tid]
        assert hashlib.sha256(row['preview'].encode()).hexdigest()==row['query_hash']
        result[k]=row['preview']
        (entry,)=files[tid]
        name,parts,_,deps,sha=entry
        assert not deps
        raw=b''.join(gzip.decompress(base64.b64decode((STORE/(h+'.js')).read_bytes().split(b'"')[3])) for h in parts)
        assert hashlib.sha256(raw).hexdigest()==sha
        p=OUT/'samples'/k/Path(name).name
        p.parent.mkdir(exist_ok=True,parents=True)
        p.write_bytes(raw)
    save(OUT/'queries.json',result)
    return result
def main(stage):
    run.OUT=OUT
    if stage=='generate':
        with ThreadPoolExecutor(6) as pool:list(pool.map(run.generate,tasks().items()))
    elif stage=='agent':run.agents()
    elif stage in ('visual','final'):run.stage(stage)
    elif stage=='prepare':prepare()

LEVELS={'base':'OK','repeat':'OK','style':'S3','date':'S2','axis':'S1','pan':'S0','value':'S0'}

def make(q,kind,folder):
    from datetime import date,timedelta
    i=['d1','t1','t2'].index(q)
    rng=random.Random(76+i)
    rows=[]
    day=date(2025,2+i,3)
    c=23+12*i
    while len(rows)<[36,48,60][i]:
        if day.weekday()<5:
            o=round(c+rng.uniform(-.42,.42),2)
            c=round(o+rng.choice([-1,1])*rng.uniform(.1,1.3),2)
            rows.append([day.isoformat(),o,round(max(o,c)+rng.uniform(.05,.6),2),round(min(o,c)-rng.uniform(.05,.6),2),c,rng.randrange(2000,18000)])
        day+=timedelta(days=1)
    folder.mkdir(exist_ok=True,parents=True)
    (folder/'quotes.csv').write_text('date,open,high,low,close,volume\n'+''.join(','.join(map(str,r))+'\n' for r in rows))
    lo=i==1
    extreme=sorted(rows,key=lambda r:r[3] if lo else -r[2])[0]
    actual=extreme[3 if lo else 2]
    shown=round(actual*(.8 if lo else 1.2),2) if kind=='value' else actual
    palette=[('#f3f6f9','#162941','#fff','#d5e0ee','#076e76'),('#0e192b','#d8e4f4','#152339','#314259','#70dcce'),('#f5f2eb','#322d32','#fffefa','#e0ddd4','#903b48')][i]
    panel='<aside style="height:318px;width:19%">行情概览<br><br>日线<br>不复权<br><br>单位　元<br><br>红涨绿跌</aside>'
    shift='clamp(drag[1]+delta,0,N-n)'
    if kind=='pan':shift='drag[1]' if i!=2 else 'delta>0&&n<N?N:clamp(drag[1]+delta,0,N-n)'
    tags=dict(NAME=['云帆','松林','月湾'][i],KEY='最低价' if lo else '最高价',NUMBER=f'{shown:.2f}',DAY=extreme[0],QUOTES=json.dumps(rows),
              HOLLOW=str(kind=='style').lower(),FIRST='3' if kind=='date' else 'X(i)',PANEL=panel if kind=='axis' else '',SHIFT=shift)
    tags.update(zip(('BG','INK','PAPER','LINE','ACCENT'),palette))
    src=Path(__file__).with_name('severity_chart.html').read_text()
    for token,v in tags.items():src=src.replace(token,v)
    dest=folder/'index.html'
    dest.write_text(src)
    return dest,dict(expected=actual,shown=shown,day=extreme[0])

def prepare():
    pages={}; labels={}
    for q,query in read(OUT/'queries.json').items():
        if q.startswith('r'):
            pages[q]=dict(q=q,query=query,path=str(next((OUT/'samples'/q).glob('*htm*'))))
            continue
        for kind,level in LEVELS.items():
            key=hashlib.sha256((q+'|'+kind).encode()).hexdigest()[:10]
            page,info=make(q,kind,OUT/'samples'/key)
            pages[key]=dict(q=q,query=query,path=str(page))
            labels[key]=dict(q=q,level=level,kind=kind,**info)
    order=list(pages)
    random.Random(7832).shuffle(order)
    save(OUT/'labels.json',labels)
    save(OUT/'pages.json',{k:pages[k] for k in order})
    save(OUT/'inputs.json',{k:v['path'] for k,v in pages.items()})

if __name__=='__main__':main(sys.argv[1])
