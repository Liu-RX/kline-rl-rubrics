"""Independent browser acceptance tests. Do not import from the evaluator."""
import csv
from playwright.sync_api import sync_playwright
from .severity import OUT,read,save,Path

def verify():
    pages=read(OUT/'pages.json')
    checks={}
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        p=b.new_page(viewport={'width':1440,'height':900},offline=True)
        p.on('pageerror',lambda e:print(e))
        for k,v in read(OUT/'labels.json').items():
            f=Path(pages[k]['path'])
            with f.with_name('quotes.csv').open() as file:rows=list(csv.DictReader(file))
            field='low' if v['q']=='t1' else 'high'
            value=(min if field=='low' else max)(float(x[field]) for x in rows)
            p.goto(f.as_uri())
            shown=float(p.locator('b').inner_text().split()[0])
            assert value==v['expected'] and (shown!=value)==(v['kind']=='value')
            state=lambda:p.locator('#dates').inner_text()
            before=state()
            assert before and (p.locator('aside').count()>0)==(v['kind']=='axis')
            p.mouse.move(710,370);p.mouse.wheel(0,-400)
            p.wait_for_function('x=>document.querySelector("#dates").textContent!==x',arg=before,timeout=2500)
            zoom=state()
            def drag(x,y):
                p.mouse.move(x,360);p.mouse.down();p.mouse.move(y,360,steps=3);p.mouse.up()
                return state()
            right=drag(550,850)
            left=drag(850,450)
            assert (not left or left==right)==(v['kind']=='pan'),(k,left,right)
            p.locator('#restore').click()
            assert state()==before
            checks[k]=dict(start=before,zoom=zoom,right=right,left=left,expected=value,shown=shown)
            print(v['q'],v['kind'],left)
        b.close()
    save(OUT/'oracle.json',checks)

if __name__=='__main__':verify()
