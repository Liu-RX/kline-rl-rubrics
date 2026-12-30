from .chart_runtime import offline
from .sample import D,read,save
from playwright.sync_api import sync_playwright
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote,urlsplit
from pathlib import Path
from kline.scoring.collect_kline_evidence import CANVAS_AUDIT
from kline.scoring.kline_qc_evidence import CHART_TEXT, DOM_DATES

from .browser_budget import limited

@limited
def capture(key, evidence=False, sliders=False, *, geometry=False, base=None, sweep=False, narrow_width=480):
    base=base or D
    if geometry:evidence=True
    f=(base/read(base/'inputs.json')[key]).resolve()
    out=base/('geometry' if geometry else 'instrumented' if evidence else 'shots')/key
    out.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        p=b.new_page(offline=True,viewport={'width':1440,'height':900},service_workers='block')
        def route(r):
            if r.request.url=='https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js' and (base/'echarts.min.js').exists():
                return r.fulfill(path=base/'echarts.min.js',content_type='application/javascript')
            if evidence and r.request.url=='https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js' and (base/'echarts-5.5.1.min.js').exists():
                return r.fulfill(path=base/'echarts-5.5.1.min.js',content_type='application/javascript')
            u=urlsplit(r.request.url)
            path=Path(unquote(u.path)).resolve()
            if u.scheme=='file' and (path==f or path.is_relative_to(f.parent) and path.suffix.lower() in ('.js','.css','.png','.jpg','.woff2','.svg')):return r.continue_()
            return offline(r)
        p.route('**/*',route)
        if evidence:p.add_init_script('('+CANVAS_AUDIT+')()')
        if geometry:p.add_init_script(path=Path(__file__).with_name('paint.js'))
        p.goto(f.as_uri(),timeout=15000)
        p.wait_for_timeout(700)
        log={}
        frames={}
        dates={}
        def snap(name,point=None):
            p.wait_for_timeout(340)
            p.screenshot(path=out/(name+'.jpg'),quality=92)
            if geometry:save(out/(name+'.json'),p.evaluate('()=>window.__qcGeometry()'))
            log[name]=point
            if evidence:
                frames[name]=p.evaluate(CHART_TEXT)
                dates[name]=p.evaluate(DOM_DATES)
        if sliders:
            from kline.scoring.kline_qc_evidence import SLIDER_HANDLES
            handles=p.evaluate(SLIDER_HANDLES)
            if handles:
                p.evaluate("y=>scrollBy({top:y-560,behavior:'instant'})",handles[0]['y'])
                p.wait_for_timeout(350)
                for i,name in enumerate(['leftEdge','rightEdge']):
                    bars=p.evaluate(SLIDER_HANDLES)
                    if not bars:break
                    bar=bars[0]
                    if not 40<bar['y']<850:
                        p.evaluate("y=>scrollBy({top:y-560,behavior:'instant'})",bar['y'])
                        p.wait_for_timeout(400)
                        bar=p.evaluate(SLIDER_HANDLES)[0]
                    x,y=bar['ends'][i],bar['y']
                    if not 0<x<1440:
                        p.evaluate('x=>scrollBy({left:x-720,behavior:"instant"})',x)
                        p.wait_for_timeout(350)
                        bars=p.evaluate(SLIDER_HANDLES)
                        if not bars:continue
                        bar=bars[0]
                        x,y=bar['ends'][i],bar['y']
                    if not (0<x<1440 and 0<y<900):continue
                    p.mouse.move(x,y,steps=6)
                    p.mouse.down()
                    try:
                        p.mouse.move(bar['targets'][i],y,steps=8)
                        snap(name,[x,y,bar['targets'][i]])
                    finally:p.mouse.up()
            save(out/'slider.json',dict(actions=log,frames=frames))
            b.close()
            print(key,len(log),flush=True)
            return
        if not sweep:snap('initial')
        boxes=p.evaluate("""()=>[...document.querySelectorAll('canvas,svg,img')].map(e=>{let r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height]}).filter(r=>r[0]>=-200&&r[1]>=0&&r[2]>200&&r[3]>110).sort((a,b)=>b[2]*b[3]-a[2]*a[3])""")
        if not boxes:
            boxes=p.evaluate("""()=>[...document.querySelectorAll('[class*=chart i],[id*=chart i],[class*=kline i]')].map(e=>{let r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height]}).filter(r=>r[0]>=0&&r[2]>200&&r[3]>110)""")
        if boxes:
            x,y,w,h=boxes[0]
            p.evaluate('y=>window.scrollTo(0,y)',y+min(h,750)/2-425)
            p.wait_for_timeout(400)
            y-=p.evaluate('window.scrollY')
            def point(a,c):return [max(3,min(1436,int(x+a*w))),max(3,min(895,int(y+c*min(h,850))))]
            if sweep:
                for anchor in (.15,.50,.85):
                    p.reload()
                    p.wait_for_timeout(750)
                    for step in range(1,7):
                        p.mouse.move(*point(anchor,.42))
                        p.mouse.wheel(0,-340)
                        p.wait_for_timeout(300)
                        p.mouse.move(2,2)
                        snap(f'zoom_{int(anchor*100)}_{step}')
                save(out/'sweep.json',frames)
                b.close()
                return
            if evidence:
                p.mouse.move(2,2)
                snap('rest')
            for name,a,c in [('hover',.45,.42),('right',.92,.28),('volume',.29,.80)]:
                pos=point(a,c)
                p.mouse.move(*pos,steps=5)
                snap(name,pos)
            if evidence:
                for name,a,c in [('priceL',.24,.38),('priceR',.73,.38),('volL',.24,.82),('volR',.73,.82)]:
                    pos=point(a,c)
                    p.mouse.move(*pos,steps=5)
                    snap(name,pos)
            p.mouse.move(*point(.60,.45))
            p.mouse.wheel(0,-430)
            snap('zoom')
            p.mouse.move(*point(.26,.42))
            p.mouse.down()
            p.mouse.move(*point(.68,.42),steps=12)
            p.mouse.up()
            snap('drag')
            if evidence:
                p.mouse.move(2,2)
                snap('panRest')
                for i,delta in enumerate([-340,-340,-340,900,900,900,900]):
                    p.mouse.move(*point(.53,.45))
                    p.mouse.wheel(0,delta)
                    p.wait_for_timeout(290)
                    p.mouse.move(2,2)
                    snap(f'wheel{i}')
            p.reload()
            p.wait_for_timeout(600)
            p.evaluate('y=>window.scrollTo(0,y)',y+h-770)
            p.mouse.move(*point(.15,.95))
            snap('bottom')
        else:
            p.mouse.move(610,475)
            snap('hover',[610,475])
        p.set_viewport_size({'width':narrow_width,'height':900})
        p.wait_for_timeout(450)
        p.wait_for_load_state('load')
        p.evaluate('window.scrollTo(0,0)')
        snap('narrow')
        save(out/'log.json',dict(boxes=boxes,shots=log))
        if evidence:
            save(out/'dates.json',dates)
            save(out/'frames.json',frames)
        b.close()
    print(key,len(log),flush=True)
if __name__=='__main__':
    import sys
    if '--replay' in sys.argv:D=D/'replay'
    keys=[k for k in read(D/'inputs.json') if '--resume' not in sys.argv or
          not (D/'instrumented'/k/'frames.json').exists()]
    with ThreadPoolExecutor(4) as p:
        list(p.map(lambda k:capture(k,'--evidence' in sys.argv or '--sliders' in sys.argv,'--sliders' in sys.argv), keys))
