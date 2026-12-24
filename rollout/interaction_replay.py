"""Replay entry points in offline Chromium. Store state changes, not judgments."""
import csv,hashlib,io,re
from playwright.sync_api import sync_playwright,Error
from .challenge import BASE,start
from .experiment import OUT,write

def state(p):
    p.wait_for_timeout(140)
    png=p.screenshot()
    return dict(view=hashlib.sha256(png).hexdigest(),text=p.locator('body').inner_text()[:300],
                pixels=p.evaluate("""()=>Array.from(document.querySelectorAll('canvas')).map(c=>{
      let g=c.getContext('2d');if(!g||c.width*c.height>5000000||!c.width||!c.height)return null;
      let a=g.getImageData(0,0,c.width,c.height).data,n=0;
      for(let i=0;i<a.length;i+=4)if(a[i+3]>120&&Math.abs(a[i]-a[i+1])>65)n++;return n})"""))

def probe(browser,case):
    folder=BASE/case.name
    path=folder/'actions.json'
    if path.exists():return
    p=start(browser,case/'submission')
    downloads=[]
    p.on('download',lambda d:downloads.append(d))
    entries=[]
    def record(name,action):
        row=dict(name=name,before=state(p))
        entries.append(row)
        downloads.clear()
        try:
            action()
            row['after']=state(p)
            for dl in downloads:
                if dl.suggested_filename.lower().endswith('.csv'):
                    rows=list(csv.reader(io.StringIO(dl.path().read_text(encoding='utf-8-sig'))))
                    if rows:row['csv']=dict(columns=len(rows[0]),rows=len(rows)-1,
                       broken=sum(len(r)!=len(rows[0]) for r in rows[1:]))
            file=f'action-{len(entries)}.png'
            p.screenshot(path=folder/file)
            row['shot']=file
        except (Error,UnicodeError,OSError,csv.Error) as e:row['error']=type(e).__name__
    buttons=p.locator('button,[role=button],input[type=button]')
    for i in range(buttons.count()):
        el=buttons.nth(i)
        name=el.evaluate("e=>e.innerText||e.title||e.value||e.id||e.getAttribute('aria-label')||'unnamed'")
        record(name,lambda:el.click(timeout=900))
        if re.search('周线|周K',name):
            hover(p,folder,record,'weekly')
    p.reload()
    p.wait_for_timeout(400)
    hover(p,folder,record,'default')
    p.context.close()
    write(path,entries)
    print(case.name,len(entries),flush=True)

def hover(p,folder,record,mode):
    boxes=[b for el in p.locator('canvas,svg').all() if (b:=el.bounding_box()) and b['width']>300]
    if not boxes:return
    box=max(boxes,key=lambda b:b['width']*b['height'])
    x=box['x']+box['width']*.4
    p.evaluate('(y)=>window.scrollBy(0,y)',box['y']+box['height']/2-450)
    y=box['y']+box['height']/2-p.evaluate('window.scrollY')
    record(mode+' hover',lambda:p.mouse.move(x,y))
    if mode=='weekly':return
    def zoom(delta):
        for _ in range(4):
            p.mouse.wheel(0,delta)
            p.wait_for_timeout(90)
    record('zoom in',lambda:zoom(-180))
    def pan():
        p.mouse.down()
        p.mouse.move(box['x']+box['width']*.91,y,steps=10)
        p.mouse.up()
    record('pan',pan)
    record('zoom out boundary',lambda:zoom(180))
    record('zoom in again',lambda:p.mouse.wheel(0,-180))

if __name__=='__main__':
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        for case in sorted((OUT/'B').glob('k*')):probe(b,case)
        b.close()
