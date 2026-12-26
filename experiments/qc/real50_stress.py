"""Separate oracle stress test. Never passed to frozen detector."""
from .real50 import *
from playwright.sync_api import sync_playwright
def check(item):
    k,a=item
    folder=OUT/'stress'/k
    folder.mkdir(exist_ok=True,parents=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        page=browser.new_page(viewport=dict(width=1440,height=900),offline=True,service_workers='block')
        page.route('**/*',lambda r:r.continue_() if r.request.url==Path(a['path']).as_uri() else r.abort())
        page.goto(Path(a['path']).as_uri())
        page.wait_for_timeout(500)
        def center():
            return page.evaluate("""()=>{const c=[...document.querySelectorAll('canvas,svg')].sort((a,b)=>b.clientWidth*b.clientHeight-a.clientWidth*a.clientHeight)[0];if(!c)return null;c.scrollIntoView({block:'center',behavior:'instant'});const b=c.getBoundingClientRect();return [b.left+b.width*.5,b.top+b.height*.42]}""")
        if not center():return
        def shot(n):
            page.mouse.move(2,2)
            page.wait_for_timeout(250)
            page.screenshot(path=str(folder/(n+'.jpg')),quality=82)
        shot('before')
        for i in range(10):
            page.mouse.move(*center())
            page.mouse.wheel(0,-200)
            page.wait_for_timeout(90)
            if i in [4,9]:shot('zoom'+str(i+1))
        browser.close()
    print(k,flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(6) as ex:list(ex.map(check,read(OUT/'pages.json').items()))
