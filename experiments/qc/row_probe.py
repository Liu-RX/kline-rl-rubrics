"""Check whether a single candle body resolves to more than one date."""
import re
from pathlib import Path
from collections import Counter
from statistics import median
from .chart_runtime import offline

HOOK="""()=>{
const C=CanvasRenderingContext2D.prototype;
for(const name of ['fillRect','strokeRect','clearRect']){
 const fn=C[name];
 C[name]=function(x,y,w,h){
   const e=this.canvas, m=this.getTransform();
   if(name==='clearRect' && w*m.a>=e.width*.95)e._bars=[];
   else if(name!=='clearRect' && w>0 && !m.b && !m.c){
     e._bars??=[];
     if(e._bars.length<5000)e._bars.push([(x+w/2)*m.a+m.e,Math.min(y,y+h)*m.d+m.f,w*m.a,Math.abs(h)*m.d])
   }
   return fn.apply(this,arguments)
 }
}
}"""
BOX="""()=>[...document.querySelectorAll('canvas,svg')].flatMap(e=>{
 const b=e.getBoundingClientRect();
 if(b.width<300||b.height<100)return [];
 if(e.tagName==='CANVAS')return (e._bars||[]).map(([x,y,w,h])=>
 [b.left+x*b.width/e.width,b.top+y*b.height/e.height,w*b.width/e.width,h*b.height/e.height]);
 return [...e.querySelectorAll('rect')].map(r=>{const a=r.getBoundingClientRect();return [a.x+a.width/2,a.y,a.width,a.height]})
})"""
def bodies(page):
    groups={}
    for x,y,w,h in page.evaluate(BOX):
        if 2.5<=w<=65 and h>=.65 and w<x<1440-w and 0<y<900:
            g=groups.setdefault(round(w),{})
            pos=round(x,1)
            if pos not in g or y<g[pos][1]:g[pos]=(x,y,w,h)
    for g in sorted(groups.values(),key=len,reverse=True):
        bars=sorted(g.values())
        if len(bars)<8:continue
        steps=[b[0]-a[0] for a,b in zip(bars,bars[1:])]
        pitch=median(steps)
        if pitch<max(4,median(b[2] for b in bars)):continue
        if sum(abs(i-pitch)<.6 for i in steps)<.88*len(steps):continue
        if min(len({round(y+t*h) for x,y,w,h in bars}) for t in (0,1))<6:continue
        return bars
    return []

DATE=re.compile(r'(?<!\d)(20\d\d)[年./-](\d{1,2})[月./-](\d{1,2})(?!\d)')
def dates(p):
    return Counter('%s-%02d-%02d'%(y,int(m),int(d)) for y,m,d in DATE.findall(p.locator('body').inner_text()))
def open_page(browser,path,html=None):
    p=browser.new_page(viewport=dict(width=1440,height=900),service_workers='block',offline=True)
    p.set_default_timeout(4000)
    p.route('**/*',lambda r:(r.fulfill(body=html,content_type="text/html; charset=utf-8") if html else r.continue_()) if r.request.url==path.as_uri() else offline(r))
    p.add_init_script('('+HOOK+')()')
    p.goto(path.as_uri(),wait_until='domcontentloaded')
    p.wait_for_timeout(500)
    return p
def sweep(p,bars):
    p.mouse.move(1,1)
    p.wait_for_timeout(180)
    initial=dates(p)
    samples=[]
    for i in sorted({round((len(bars)-1)*a) for a in (.22,.42,.63,.81)}):
        x,y,w,h=bars[i]
        if h<2 or y+h/2>=895:continue
        def hover(dx):
            p.mouse.move(x+w*dx,y+h/2)
            p.wait_for_timeout(120)
            delta=list(dates(p)-initial)
            return delta[0] if len(delta)==1 else ''
        days=[hover(j) for j in (-.29,0,.29)]
        if not all(days):continue
        if len(set(days))>1 and days!=[hover(j) for j in (-.29,0,.29)]:continue
        samples.append(dict(i=i,box=bars[i],days=days))
    return samples
def measure(browser,path):
    p=open_page(browser,path)
    try:
        bars=bodies(p)
        samples=sweep(p,bars) if bars else []
        return dict(n=len(bars),samples=samples,split=sum(len(set(s['days']))>1 for s in samples))
    finally:p.context.close()

def split_sites(samples):
    import datetime as dt
    out=[]
    for s in samples:
        a,b,c=s['days']
        if a==c or b not in (a,c):continue
        try:gap=(dt.date.fromisoformat(c)-dt.date.fromisoformat(a)).days
        except ValueError:continue
        if 1<=gap<=15:out.append(s)
    return out if len({s['days'][0] for s in out})>=2 else []

def confirm_split(samples,folder):
    sites=split_sites(samples)
    return ('同一实体内部重复悬浮时交易日发生变化。'+'，'.join(
        f"横坐标 {s['box'][0]:.1f} 左中右分别为 {' / '.join(s['days'])}" for s in sites[:2])) if sites else ''
