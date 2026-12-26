"""Paired frozen experiments, branches share the same raw judgments."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys,random,hashlib,json
from .. import eight_run as run
from ..crossover import HOME,ROOT,save,read
BASE=HOME/'severity01'
OUT=HOME/'abc01'
FIN='使用附件 quotes.csv 的 AAPL.O 冻结日行情样本，按全部行画本地可打开的交互式日K线和成交量（股），悬停能看日期、前复权开高低收和成交量。原始价格单位美元，按当日因子除以末日因子前复权，保留原始精度计算；列出全区间最高价及日期、首尾收盘涨跌幅、按收盘计算的最大回撤、最后一天的5日均线。价格显示至美分，百分比保留两位；说明来源和口径。无需联网。'
def inputs():
    queries={q:read(BASE/'queries.json')[q] for q in ('r0','r1','r2')}
    queries['f']=read(HOME/'five/pages.json')['c033c0efd8']['query']
    queries['a']=FIN
    return queries

def generate():
    qs=inputs()
    for q in ('r0','r1','r2','f'):
        existing=BASE/'rules'/f'{q}.json' if q!='f' else HOME/'five/new/rules/c033c0efd8.json'
        spec=read(existing);assert spec['query']==qs[q]
        save(OUT/'rules'/f'{q}.json',spec)
    run.generate(('a',FIN))

def main(stage):
    run.OUT=OUT
    if len(sys.argv)>2:
        cohort=sys.argv[2]
        def subset(p):
            d=read(p)
            if p==OUT/'pages.json':
                return {k:v for k,v in d.items() if (v['q']=='a')==(cohort=='finance')}
            return d
        run.read=subset
    if stage=='generate':generate()
    elif stage=='agent':run.agents()
    elif stage in ('visual','final'):run.stage(stage)
    elif stage=='prepare':prepare()

def change(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)

def interactions():
    src={q:Path(read(BASE/'pages.json')[q]['path']).read_text() for q in ('r0','r1','r2')}
    x=src['r0']
    yield 'r0','OK','原件 · 常规浮窗',x
    yield 'r0','S1','浮窗占据半幅图',change(x,'.tip{','.tip{width:58%;min-height:76%;')
    yield 'r0','S0','鼠标无法拖选',change(x,'drag={x0:pos(e).x,x1:pos(e).x}', 'drag=null')
    x=src['r1']
    y=change(x,'function showEv(ev, el){',"""document.addEventListener('keydown',e=>{if(e.key==='Escape')evbox.style.display='none'})
canvas.addEventListener('mousedown',()=>evbox.style.display='none')
evbox.addEventListener('click',()=>evbox.style.display='none')
evbox.style.cursor='pointer';evbox.title='点击关闭'
function showEv(ev, el){""")
    y=change(y,"function setRange(i0,i1){","function setRange(i0,i1){evbox.style.display='none';")
    yield 'r1','OK','可关闭、切换清除',y
    yield 'r1','S1','原件 · 弹框跨区间残留',x
    x=src['r2']
    yield 'r2','OK','原件 · 正常量价',x
    yield 'r2','S1','量柱相对日期错一日',change(x,'const yv = yV(b.v);','const yv = yV(VIEW[(i+1)%VIEW.length].v);')
    x=Path(read(HOME/'five/pages.json')['c033c0efd8']['path']).read_text()
    i=x.index('function clampOff()'); j=x.index("cv.addEventListener('mousedown'",i)
    fixed=x[:i]+"""function clampOff(){
off=Math.max(0,Math.min(off,Math.max(0,(DATA.length-1)*pxPerDay-(W-PADL-PADR))));
}
"""+x[j:]
    yield 'f','OK','平移边界修复',fixed
    yield 'f','S1','平移仅单向有效',change(fixed,'off=dragOff+dx;', 'off=dragOff+Math.max(0,dx);')
    yield 'f','S0','原件 · 连续左拖空白',x

def prepare(skip_fin=False):
    qs=inputs();pages={};labels={}
    def add(q,level,desc,html,source=None):
        k=hashlib.sha256(('v1'+q+html).encode()).hexdigest()[:10]
        p=OUT/'pages'/k/'index.html';p.parent.mkdir(exist_ok=True,parents=True)
        p.write_text(html)
        if source:(p.parent/'quotes.csv').write_text(source)
        pages[k]=dict(path=str(p),q=q,query=qs[q])
        labels[k]=dict(q=q,level=level,desc=desc)
    for item in interactions():add(*item)
    if not skip_fin:
        from .finance import financial
        for item in financial():add(*item)
    save(OUT/'labels.json',labels)
    order=list(pages);random.Random(6431).shuffle(order)
    save(OUT/'pages.json',{k:pages[k] for k in order})
    save(OUT/'inputs.json',{k:p['path'] for k,p in pages.items()})
if __name__=='__main__':main(sys.argv[1])
