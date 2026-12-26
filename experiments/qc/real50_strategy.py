"""Case audit of a published trade table. No changes to evaluator or labels."""
from .real50 import *
from playwright.sync_api import sync_playwright
from math import prod
def main():
    key='fa6776becd'
    dest=OUT/'diverse'/'strategy'
    dest.mkdir(parents=True,exist_ok=True)
    uri=Path(read(OUT/'pages.json')[key]['path']).as_uri()
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        t=b.new_page(viewport=dict(width=1440,height=960),offline=True,service_workers='block')
        t.route('**/*',lambda r:r.continue_() if r.request.url==uri else r.abort())
        t.goto(uri)
        t.locator('#tradesTable').scroll_into_view_if_needed()
        t.evaluate('window.scrollTo(0,document.body.scrollHeight)')
        t.screenshot(path=dest/'table.jpg')
        data=t.evaluate("""()=>({quotes:DATA,signal:sig.map(s=>[DATA[s.bi][0],DATA[s.si][0]]),end:stratEQ.at(-1),table:[...document.querySelectorAll('#tradesTable tr')].map(tr=>[...tr.querySelectorAll('td')].map(td=>td.innerText)).filter(a=>a.length),summary:document.querySelector('#strategySummary').innerText})""")
        b.close()
    prices={d:c for d,o,h,l,c,*other in data.pop('quotes')}
    rows=data['table']
    legs=[float(r[4])/float(r[2]) for r in rows]
    assert all(prices[r[1]]==float(r[2]) and prices[r[3]]==float(r[4]) for r in rows)
    signal=prod(prices[v]/prices[u] for u,v in data['signal'])
    assert abs(signal-data['end'])<1e-6
    data.update(wins=sum(x>1 for x in legs),flat=sum(x==1 for x in legs),losses=sum(x<1 for x in legs),
                return_from_table=prod(legs)-1,return_from_curve=signal-1)
    print({k:v for k,v in data.items() if k not in ('summary','table')})
    save(dest/'audit.json',data)
if __name__=='__main__':main()
