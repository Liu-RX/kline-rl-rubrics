"""Read only explicit inputs. Offline browser served from a synthetic origin."""
import csv, io, hashlib, json, mimetypes
from urllib.parse import urlsplit,unquote
from tempfile import TemporaryDirectory
from .workspace import Workspace,STATIC,ORIGIN
from .browser_cli import ACTIONS, BrowserCLI
from decimal import Decimal as D
from pathlib import Path
from playwright.sync_api import sync_playwright


def compute(rows):
    if not rows:
        raise ValueError('no market data for requested range')
    if any(a['date']>=b['date'] for a,b in zip(rows,rows[1:])):
        raise ValueError('duplicate/unsorted observations')
    prices=[D(r['close']) for r in rows]
    if min(prices)<=0:
        raise ValueError('nonpositive price')
    peak=top=bottom=0
    draw=D(0)
    for i,p in enumerate(prices):
        if p>prices[peak]:
            peak=i
        loss=1-p/prices[peak]
        if loss>draw:
            top,bottom,draw=peak,i,loss
    facts=dict(first=rows[0],last=rows[-1],n=len(rows),
               return_pct=str((prices[-1]/prices[0]-1)*100),
               drawdown_pct=str(draw*100),peak=rows[top],trough=rows[bottom])
    if all(r.get('high') and r.get('low') for r in rows):
        facts.update(highest=max(rows,key=lambda r:D(r['high'])),lowest=min(rows,key=lambda r:D(r['low'])))
    if all(r.get('volume') for r in rows):
        facts['max_volume_shares']=max(rows,key=lambda r:D(r['volume']))
    if all(r.get('prev_close') and D(r['prev_close'])>0 for r in rows):
        facts['up_days_vs_declared_prev']=sum(D(r['close'])>D(r['prev_close']) for r in rows)
    if len(rows)>=20:
        ma=sum(prices[-20:])/20
        facts.update(ma20=str(ma),bias_pct=str((prices[-1]/ma-1)*100))
    if all(r.get('amount') and r.get('volume') for r in rows):
        volume=sum(D(r['volume']) for r in rows)
        amount=sum(D(r['amount']) for r in rows)
        facts.update(amount=str(amount),volume=str(volume),vwap=str(amount/volume) if volume else None)
    return facts


class Tools:
    def __init__(self,page,market,folder,workspace=None):
        self.html=page.read_text(encoding='utf-8-sig')
        self.market=[]
        self.origin='supplied_csv'
        if market:
            with market.open(encoding='utf-8-sig') as f:
                self.market=list(csv.DictReader(f))
            if market.with_suffix('.meta.json').exists():
                self.origin='actor_workspace'
        self.ws=Workspace(workspace) if workspace else None
        from .series import series
        self.sources=series(self.ws)
        self.current=page.resolve().relative_to(self.ws.root).as_posix() if workspace else None
        self.folder=folder
        self.log=[]
        assets={}
        manifest=page.parent/'assets.json'
        if not self.ws and manifest.is_file():
            root=(page.parent/'assets').resolve()
            for name,checksum in json.loads(manifest.read_text()).items():
                f=(root/name).resolve()
                if f.parent!=root or f.name!=name or f.is_symlink() or root.parent!=page.parent.resolve():
                    raise ValueError('asset path')
                data=f.read_bytes()
                if hashlib.sha256(data).hexdigest()!=checksum:
                    raise ValueError('stale asset')
                assets['/'+name]=data
        self.assets=list(assets)
        self.pw=None
        self._assets=assets

    def launch(self):
        assets=self._assets
        self.pw=sync_playwright().start()
        self.profile=TemporaryDirectory(prefix='kline-cdp-')
        self.browser=self.pw.chromium.launch_persistent_context(
            self.profile.name,args=['--remote-debugging-port=0','--remote-debugging-address=127.0.0.1'],
            service_workers='block',viewport={'width':1440,'height':900})
        self.p=self.browser.pages[0]
        self.errors=[]
        self.p.on('pageerror',lambda e:self.errors.append(str(e)[:180]))
        self.cli=BrowserCLI(self.profile.name)
        self.p.set_default_timeout(3000)
        url=self.ws.url(self.current) if self.ws else ORIGIN
        def serve(route):
            req=route.request.url
            if self.ws:
                key=unquote(urlsplit(req).path[1:])
                if req.startswith(ORIGIN) and key in self.ws.files and Path(key).suffix.lower() in STATIC:
                    return route.fulfill(path=str(self.ws.path(key)))
                return route.abort()
            if req==url:
                return route.fulfill(content_type='text/html',body=self.html)
            path=unquote(urlsplit(req).path)
            if req.startswith(url) and path in assets:
                return route.fulfill(content_type=mimetypes.guess_type(path)[0] or 'application/octet-stream',
                                     body=assets[path])
            return route.abort()
        self.p.context.route('**/*',serve)
        self.p.context.route_web_socket('**/*',lambda ws:ws.close())
        self.p.goto(url)

    def close(self):
        if not self.pw:
            return
        try:
            self.cli.close()
        finally:
            self.browser.close()
            self.pw.stop()
            self.profile.cleanup()

    def call(self,c):
        if isinstance(c.get('args'),dict):
            c={**c['args'],**c}
            c.pop('args')
        if c.get('tool')=='agent-browser' and c.get('action') in ACTIONS:
            c=dict(c,tool=c['action'])
        entry=dict(id=len(self.log)+1,call=c)
        self.log.append(entry)
        try:
            entry['result']=self.execute(c,entry['id'])
        except Exception as e:
            entry['error']=str(e)[:200]

    def execute(self,c,n):
        t=c['tool']
        if t=='list_files' and self.ws:
            return dict(files=self.ws.index(),delivered=self.ws.delivered)
        if t=='image_file' and self.ws:
            path=self.ws.path(c['path'])
            if path.suffix.lower()!='.png' or path.stat().st_size>6000000:
                raise ValueError('expected PNG under 6MB')
            data=path.read_bytes()
            if not data.startswith(b'\x89PNG\r\n\x1a\n'):
                raise ValueError('invalid PNG')
            image=f'asset{n}.png'
            (self.folder/image).write_bytes(data)
            return dict(image=image,path=c['path'],origin='workspace attachment, not live browser')
        if t=='read':
            if c.get('path') and not self.ws:
                raise ValueError('no workspace')
            s=self.ws.text(c.get('path') or self.current) if self.ws else self.html
            i=max(0,int(c.get('offset',0)))
            if c.get('find'):
                i=max(0,s.index(c['find'],i)-100)
            return dict(offset=i,text=s[i:i+3000],length=len(s),truncated=i>0 or len(s)>i+3000)
        if t=='math':
            if 'series' in c:
                from .series import calculate
                return calculate(self.sources,c)
            data=[r for r in self.market if c.get('start','')<=r['date']<=c.get('end','9999')]
            return dict(origin=self.origin,**compute(data))
        if not self.pw:
            self.launch()
        p=self.p
        if t=='table':
            index=max(0,int(c.get('index',0)))
            offset=max(0,int(c.get('offset',0)))
            return p.locator('table').evaluate_all("""(nodes,[index,start])=>{
                const data=nodes.slice(0,30).map((t,i)=>({index:i,total:t.rows.length,
                  visible:t.getClientRects().length>0,head:t.rows[0]?.innerText.slice(0,220),
                  last:t.rows[t.rows.length-1]?.innerText.slice(0,220)}))
                const rows=nodes[index]?.rows||[]
                return {tables:data,offset:start,rows:Array.from(rows).slice(start,start+10)
                  .map(r=>r.innerText.slice(0,480)),more:rows.length>start+10}
            }""",[index,offset])
        start_errors=0 if not any('image' in e.get('result',{}) for e in self.log) else len(self.errors)
        before=p.locator('body').inner_text()[:1800]
        if 'width' in c:
            p.set_viewport_size(dict(width=max(320,min(1920,int(c['width']))),height=900))
        extra={}
        if t in ('hover','zoom','click_xy','drag'):
            points=[('x','y')]+([('x2','y2')] if t=='drag' else [])
            for x,y in points:
                if not (0<=c[x]<p.viewport_size['width'] and 0<=c[y]<p.viewport_size['height']):
                    raise ValueError('point outside viewport, use center_chart or scroll, then recalculate coordinates')
            extra['hit']=p.evaluate('''([x,y])=>{
                const e=document.elementFromPoint(x,y);
                return e && [e.tagName,e.id,e.className?.baseVal||String(e.className)].join(' ').slice(0,140)
            }''',[c['x'],c['y']])
        if t=='open_page' and self.ws:
            p.goto(self.ws.url(c['path']))
            self.current=c['path']
            self.cli.baseline=None
        elif t=='center_chart':
            p.locator('canvas,svg').evaluate_all('''nodes=>{
              const [main]=nodes.filter(e=>e.getBoundingClientRect().width>100)
               .sort((a,b)=>b.clientWidth*b.clientHeight-a.clientWidth*a.clientHeight);
              if (!main) throw Error("no chart");
              main.scrollIntoView({block:"center",behavior:"instant"});
            }''')
        elif t in ACTIONS:
            extra=self.cli.run(c,n)
            if t not in ('click_ref','hover_ref'):
                return extra
        elif t=='click_xy':
            p.mouse.click(c['x'],c['y'])
        elif t=='click':
            p.get_by_text(c['text'],exact=True).first.click()
        elif t=='export':
            with p.expect_download() as d:
                p.get_by_text(c['text'],exact=True).first.click()
            rows=list(csv.reader(io.StringIO(d.value.path().read_text(encoding='utf-8-sig')),strict=True))
            return dict(rows=len(rows),widths=sorted(set(map(len,rows))),sample=rows[:3]+rows[-1:])
        elif t in ('hover','zoom','drag'):
            p.mouse.move(c['x'],c['y'])
            if t=='zoom':
                p.mouse.wheel(0,c['dy'])
            if t=='drag':
                p.mouse.down()
                p.mouse.move(c['x2'],c['y2'],steps=10)
                p.mouse.up()
        elif t=='scroll':
            p.mouse.wheel(0,c['dy'])
        elif t=='reset':
            p.reload()
        elif t!='view':
            raise ValueError('unknown tool')
        p.wait_for_timeout(300)
        image=f'{n}.png'
        p.screenshot(path=self.folder/image)
        bounds=p.locator('canvas,svg').evaluate_all('''nodes => nodes.map(e=>{
          const {x,y,width,height}=e.getBoundingClientRect();
          return {tag:e.tagName,x,y,width,height}
        }).filter(r=>r.width>100 && r.height>60).slice(0,12)''')
        body=p.locator('body').inner_text()
        return dict(before=before,after=body[:3000],length=len(body),truncated=len(body)>3000,image=image,
                    charts=bounds,page=self.current,errors=self.errors[start_errors:][:4],
                    viewport=p.viewport_size,overflow=p.evaluate('document.documentElement.scrollWidth-innerWidth'),**extra)
