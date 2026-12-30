"""Goal-based browser probes. Failures and unchanged frames are never verdicts."""
import hashlib, re
from pathlib import Path
from io import BytesIO
from PIL import Image,ImageChops,ImageStat
from playwright.sync_api import sync_playwright, Error
from .browser_budget import limited
from .chart_runtime import offline
from kline.scoring.atomic import save

# Plotly may put the two plots inside a single SVG. Prefer actual hit regions.
BOXES="""() => {
const rect=e=>{const {x,y,width:w,height:h}=e.getBoundingClientRect();return {x,y,w,h}};
const usable=r=>r.w>240&&r.h>52&&r.x>=-5&&r.x+r.w<=innerWidth+8;
let hits=[...document.querySelectorAll('.nsewdrag')].map(rect).filter(usable);
let boxes=hits.length?hits:[...document.querySelectorAll('canvas,svg')].map(rect).filter(usable);
return boxes.sort((a,b)=>b.w*b.h-a.w*a.h)
}"""


def change(a,b):
    with Image.open(BytesIO(a)) as x, Image.open(BytesIO(b)) as y:
        return ImageStat.Stat(ImageChops.difference(x.resize((360,225)),y.resize((360,225))).convert('L')).mean[0]


def paired_boxes(boxes):
    a=boxes[0]
    for b in boxes[1:]:
        if (a['y']+a['h']-5<=b['y']<a['y']+a['h']+200 and
            abs(a['x']-b['x'])<60 and abs(a['w']-b['w'])<90):
            return a,b
    return a,None


def paired_hits(page,a,b):
    # Closest-point hover needs a real hit on both panels. Use visible glyph boxes.
    if b:
        boxes=page.evaluate("""()=>[...document.querySelectorAll('svg path,svg rect')].map(e=>e.getBoundingClientRect())
            .filter(r=>r.width>0&&r.width<32&&r.height>2&&r.height<700&&r.y>=0&&r.y+r.height/2<900)
            .map(r=>[r.x,r.right,r.y+r.height/2])""")
        def inside(t):
            return [(l,r,y) for l,r,y in boxes if t['x']<=l<r<=t['x']+t['w'] and t['y']<y<t['y']+t['h']]
        lower=inside(b)
        pairs=[]
        for l,r,y in inside(a):
            x=int((l+r)/2)
            v=next((cy for left,right,cy in lower if left<=x<=right),None)
            if v is not None:pairs.append((x,int(y),int(v)))
        if len(pairs)>=3:
            pairs.sort()
            return [pairs[0],pairs[-1]]
    return [(int(a['x']+a['w']*f),int(a['y']+a['h']*.46),
             int(b['y']+b['h']*.5 if b else a['y']+a['h']*.84)) for f in (.13,.68)]


def probe(page,folder):
    data=dict(frames={},steps=[],controls=[],downloads=[])
    def wait(n=200):page.wait_for_timeout(n)
    def snap(name,**meta):
        wait(180)
        img=page.screenshot(type='jpeg',quality=92)
        (folder/(name+'.jpg')).write_bytes(img)
        data['frames'][name]=meta
        return img
    def reset():
        page.evaluate('scrollTo(0,0)')
        wait(300)
        boxes=page.evaluate(BOXES)
        if not boxes:return None,None
        a,b=paired_boxes(boxes)
        y=a['y']
        page.evaluate('y=>scrollTo(0,Math.max(0,y-50))',y)
        wait(260)
        boxes=page.evaluate(BOXES)
        return paired_boxes(boxes) if boxes else (None,None)
    a,b=reset()
    if not a:return data
    data.update(main=a,secondary=b)
    x=int(a['x']+a['w']*.5)
    y=int(min(820,a['y']+a['h']*.46))
    if y<5:return data
    def axes():
        return page.evaluate("""()=>{const t=document.querySelector('.js-plotly-plot')?._fullLayout;
            return t?[t.xaxis?.range,t.yaxis?.range]:null}""")
    initial_axes=axes()
    snap('full',action='初始')
    # Test paired dates directly, including independent volume canvases.
    if b or a['h']>350:
        for i,(xx,price_y,volume_y) in enumerate(paired_hits(page,a,b)):
            for part,yy in [('price',price_y),('volume',volume_y)]:
                if not 0<yy<900:continue
                page.mouse.move(xx,yy,steps=4)
                wait(220)
                snap(part+str(i),x=xx,y=yy,readout=page.evaluate("""()=>[...document.querySelectorAll('.hoverlayer text,[role=tooltip]')].filter(e=>e.getBoundingClientRect().width).map(e=>e.textContent).join(' ').slice(0,220)"""))
    page.mouse.move(x,y)
    wait()
    last=page.screenshot(type='jpeg')
    stale=0
    start=page.evaluate('scrollY')
    for n in range(1,23):
        page.mouse.wheel(0,-160)
        wait(145)
        if abs(page.evaluate('scrollY')-start)>5:
            page.evaluate('v=>scrollTo(0,v)',start)
            wait()
            data['steps'].append('pageScroll')
            break
        now=page.screenshot(type='jpeg')
        delta=round(change(last,now),3)
        last=now
        data['steps'].append(delta)
        stale=stale+1 if delta<.22 else 0
        if stale>=2:break
        if n in (5,10,15):
            snap('scale'+str(n),wheel=n)
    page.mouse.move(3,4)
    wait(350)
    snap('deep',action='滚轮结束移出',wheel=n)
    final_axes=axes()
    if initial_axes and final_axes:
        data['axisRanges']=[initial_axes,final_axes]
        data['twoAxisZoom']=all(i and j and i!=j for i,j in zip(initial_axes,final_axes))
    # Slider position alone cannot demonstrate that the oldest date is reachable.
    sliders=page.locator('input[type=range]:visible')
    if sliders.count():
        s=sliders.first
        box=s.bounding_box()
        if box and box['width']>100:
            data['sliderCount']=sliders.count()
            for i,value in enumerate((.48,.10)):
                s.click(position=dict(x=box['width']*value,y=box['height']/2),timeout=1200)
                page.evaluate('v=>scrollTo(0,v)',start)
                page.mouse.move(4,4)
                wait(300)
                snap('slider'+str(i),value=s.input_value())
    for label,sign in [('early',1),('late',-1)]:
        prev=page.screenshot(type='jpeg',quality=92)
        for j in range(5):
            page.mouse.move(x-sign*a['w']*.27,y)
            page.mouse.down()
            page.mouse.move(x+sign*a['w']*.27,y,steps=12)
            page.mouse.up()
            page.mouse.move(3,4)
            wait(230)
            cur=page.screenshot(type='jpeg',quality=92)
            if change(prev,cur)<.22:break
            prev=cur
        snap(label,drags=j+1,direction='向右' if sign==1 else '向左')
    return data


def controls(page,folder,data):
    items=page.locator('button:visible,[role=button]:visible,a[download]:visible')
    seen=set()
    for i in range(min(45,items.count())):
        btn=items.nth(i)
        label=btn.evaluate("e=>(e.innerText||e.title||e.getAttribute('aria-label')||'').trim()",timeout=800)
        if not label or label in seen or len(label)>18:continue
        seen.add(label)
        if re.fullmatch(r'(?:导出|下载|保存)(?:为)?(?:图片|图表|数据|PNG|CSV)?',label,re.I):
            if data['downloads']:continue
            try:
                with page.expect_download(timeout=2000) as dl:btn.click(timeout=1000)
                path=dl.value.path()
                raw=path.read_bytes()
                result=dict(size=len(raw),sha=hashlib.sha256(raw).hexdigest(),label=label)
                if raw.startswith((b'\x89PNG',b'\xff\xd8')):
                    with Image.open(BytesIO(raw)) as im:
                        result['sizePx']=im.size
                        im.verify()
                else:result['preview']=raw[:240].decode('utf8','replace')
                data['downloads'].append(result)
            except (OSError,Error):data['downloads'].append(dict(label=label,unverified=True))
        elif len(data['controls'])<4 and re.fullmatch(r'(?:近|最近)?(?:\d+|一|三|六)(?:个)?[月年]|全年|全部|.{1,9}(?:指数|成指|综指)|沪深300|上证50|前复权|不复权',label):
            try:
                btn.click(timeout=950)
                page.wait_for_timeout(420)
                name='switch'+str(len(data['controls']))
                page.screenshot(path=folder/(name+'.jpg'),quality=92)
                data['frames'][name]=dict(action=label)
                data['controls'].append(label)
            except Error:continue


@limited
def capture(path,folder):
    folder.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        try:
            p=browser.new_page(viewport=dict(width=1440,height=900),service_workers='block')
            p.set_default_timeout(4000)
            p.route('**/*',lambda r:r.continue_() if r.request.url.startswith('file:') else offline(r))
            p.goto(Path(path).resolve().as_uri(),wait_until='domcontentloaded')
            p.wait_for_timeout(500)
            data=probe(p,folder)
            p.reload(wait_until='domcontentloaded')
            p.wait_for_timeout(500)
            controls(p,folder,data)
            save(folder/'probe.json',data)
            return data
        finally:browser.close()
