"""Exercise zoom past the full extent and collect actual tooltip text across the chart."""
from .interaction_replay import BASE,OUT,start,state,write,re,sync_playwright

def probe(browser,case):
    dest=BASE/case.name
    if (dest/'limits.json').exists():return
    p=start(browser,case/'submission')
    data={}
    def chart():
        boxes=[b for el in p.locator('canvas,svg').all() if (b:=el.bounding_box()) and b['width']>300]
        if not boxes:return
        box=max(boxes,key=lambda b:b['width']*b['height'])
        p.evaluate('(y)=>window.scrollBy(0,y)',box['y']+box['height']/2-450)
        return box['x'],box['width'],box['y']+box['height']/2-p.evaluate('window.scrollY')
    def sweep(name):
        loc=chart()
        if not loc:return
        left,width,y=loc
        captures=[]
        for j in range(3,39):
            p.mouse.move(left+width*j/40,y)
            p.wait_for_timeout(28)
            text=p.evaluate("""()=>Array.from(document.querySelectorAll('[class*=tooltip i],[id*=tooltip i],[class*=tip i],[id*=tip i],[role=tooltip]')).filter(e=>e.offsetWidth&&e.offsetHeight).map(e=>e.innerText).filter(Boolean).join(' ').slice(0,450)""")
            if text:captures.append([j,text])
        data[name]=captures
    loc=chart()
    if loc:
        left,width,y=loc
        def snap(name):
            data[name]=state(p)
            p.screenshot(path=dest/(name+'.png'))
        p.mouse.move(left+width*.5,y)
        snap('before')
        for dy in [-220]*4:
            p.mouse.wheel(0,dy);p.wait_for_timeout(90)
        p.mouse.down()
        p.mouse.move(left+width*.94,y,steps=8)
        p.mouse.up()
        snap('panned')
        for dy in [220]*7:
            p.mouse.wheel(0,dy);p.wait_for_timeout(90)
        snap('beyond')
        p.mouse.wheel(0,-220)
        snap('again')
        p.reload()
        p.wait_for_timeout(300)
        sweep('daily')
        weekly=p.locator('button,[role=button]').filter(has_text=re.compile('周线|周K'))
        if weekly.count() and weekly.first.is_visible():
            weekly.first.click()
            p.wait_for_timeout(200)
            sweep('weekly')
    p.context.close()
    write(dest/'limits.json',data)
    print(case.name,flush=True)

def run(cases):
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        for case in cases:probe(b,case)
        b.close()

if __name__=='__main__':
    from concurrent.futures import ThreadPoolExecutor
    cases=sorted((OUT/'B').glob('k*'))
    with ThreadPoolExecutor(4) as pool:list(pool.map(run,[cases[i::4] for i in range(4)]))
