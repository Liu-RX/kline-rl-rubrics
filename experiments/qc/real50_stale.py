"""Identify visible dates that refresh at a stationary pointer after state changes."""
from .real50 import *
from playwright.sync_api import sync_playwright
import re
SLOW='--settle' in sys.argv
BASE=OUT/'diverse'/('settled' if SLOW else 'pointer')
def test(item, fraction=.33):
    k,p=item
    f=BASE/k
    f.mkdir(exist_ok=True,parents=True)
    if (f/'result.json').exists():return
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        t=b.new_page(viewport=dict(width=1440,height=900),offline=True,service_workers='block')
        uri=Path(p['path']).as_uri()
        t.route('**/*',lambda r:r.continue_() if r.request.url==uri else r.abort())
        t.goto(uri)
        t.wait_for_timeout(370)
        x,y=t.evaluate("""fraction=>{let c=[...document.querySelectorAll('canvas,svg')].sort((a,b)=>b.clientWidth*b.clientHeight-a.clientWidth*a.clientHeight)[0];c.scrollIntoView({block:'center',behavior:'instant'});let r=c.getBoundingClientRect();return [Math.floor(r.x+fraction*r.width),Math.floor(r.y+.44*r.height)]}""",fraction)
        def readout():
            t.wait_for_timeout(230)
            return t.evaluate("""()=>[...document.querySelectorAll('body *')].filter(e=>{let s=getComputedStyle(e),r=e.getBoundingClientRect();return ['fixed','absolute'].includes(s.position)&&s.visibility==='visible'&&+s.opacity>.5&&r.width>35&&r.height>20&&r.height<480&&r.x<innerWidth&&r.y<innerHeight&&/开|收|高|低/.test(e.innerText)}).map(e=>e.innerText).filter(s=>s.length<550).join(' ')""")
        def date():
            found=set(re.findall(r'20\d\d[-./年]\d{1,2}[-./月]\d{1,2}',readout()))
            return next(iter(found)) if len(found)==1 else None
        t.mouse.move(x,y)
        a=date()
        def run(mode):
            if SLOW:t.wait_for_timeout(2000)
            before=date()
            t.screenshot(path=str(f/(mode+'.jpg')),quality=83)
            t.mouse.move(x+1,y)
            t.mouse.move(x,y)
            if SLOW:t.wait_for_timeout(550)
            after=date()
            t.screenshot(path=str(f/(mode+'After.jpg')),quality=83)
            return [before,after]
        d=dict(x=x,y=y,start=a)
        for i in range(4):
            t.mouse.wheel(0,-350)
            t.wait_for_timeout(150)
        d['wheel']=run('wheel')
        t.set_viewport_size(dict(width=760,height=900))
        t.wait_for_timeout(500)
        d['resize']=run('resize')
        save(f/'result.json',d)
        print(k,d,flush=True)
        b.close()
if __name__=='__main__':
    with ThreadPoolExecutor(7) as ex:list(ex.map(test,read(OUT/'pages.json').items()))
