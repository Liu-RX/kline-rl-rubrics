"""Read only explicit inputs. Offline browser served from a synthetic origin."""
import csv, io
from decimal import Decimal as D
from pathlib import Path
from playwright.sync_api import sync_playwright


def compute(rows):
    if not rows or any(a['date']>=b['date'] for a,b in zip(rows,rows[1:])):
        raise ValueError('missing/unsorted observations')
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
    if len(rows)>=20:
        ma=sum(prices[-20:])/20
        facts.update(ma20=str(ma),bias_pct=str((prices[-1]/ma-1)*100))
    if all(r.get('amount') and r.get('volume') for r in rows):
        volume=sum(D(r['volume']) for r in rows)
        amount=sum(D(r['amount']) for r in rows)
        facts.update(amount=str(amount),volume=str(volume),vwap=str(amount/volume) if volume else None)
    return facts


class Tools:
    def __init__(self,page,market,trace,folder):
        self.html=page.read_text(encoding='utf-8-sig')
        self.market=list(csv.DictReader(market.open(encoding='utf-8-sig'))) if market else []
        self.trace=trace
        self.folder=folder
        self.log=[]
        self.pw=sync_playwright().start()
        self.browser=self.pw.chromium.launch()
        self.p=self.browser.new_page(service_workers='block',viewport={'width':1440,'height':900})
        self.p.set_default_timeout(3000)
        url='https://artifact.invalid/'
        self.p.context.route('**/*',lambda r:r.fulfill(content_type='text/html',body=self.html)
                             if r.request.url==url else r.abort())
        self.p.context.route_web_socket('**/*',lambda ws:ws.close())
        self.p.goto(url)

    def close(self):
        self.browser.close()
        self.pw.stop()

    def call(self,c):
        entry=dict(id=len(self.log)+1,call=c)
        self.log.append(entry)
        try:
            entry['result']=self.execute(c,entry['id'])
        except Exception as e:
            entry['error']=str(e)[:200]

    def execute(self,c,n):
        t=c['tool']
        if t in ('read','trace'):
            s=self.html if t=='read' else self.trace.read_text()
            i=max(0,int(c.get('offset',0)))
            if c.get('find'):
                i=max(0,s.index(c['find'],i)-100)
            return dict(offset=i,text=s[i:i+3000])
        if t=='math':
            data=[r for r in self.market if c.get('start','')<=r['date']<=c.get('end','9999')]
            return compute(data)
        p=self.p
        before=p.locator('body').inner_text()[:1800]
        if 'width' in c:
            p.set_viewport_size(dict(width=max(320,min(1920,int(c['width']))),height=900))
        if t=='click':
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
        return dict(before=before,after=p.locator('body').inner_text()[:3000],image=image)
