"""Check whether desktop high-DPI rendering stretches a chart bitmap."""
from .display_probe import OUT, HOME, pairs, read, save
from playwright.sync_api import sync_playwright
from pathlib import Path

def measure():
    paths=read(HOME/'inputs.json')
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for p in pairs():
            for field in ('pass_id','fail_id'):
                k=p[field]
                source=Path(paths[k]).resolve()
                target=OUT/k/'density.json'
                if target.exists() or not source.exists():continue
                page=browser.new_page(offline=True,service_workers='block',viewport={'width':1440,'height':900},device_scale_factor=2)
                page.route('**/*',lambda r:r.continue_() if r.request.url==source.as_uri() else r.abort())
                try:
                    page.goto(source.as_uri(),timeout=12000)
                    page.wait_for_timeout(950)
                    data=page.evaluate("""() => Array.from(document.querySelectorAll('canvas'), c=>{
                    const r=c.getBoundingClientRect();
                    return [r.width,r.height,c.width,c.height,devicePixelRatio]
                    }).filter(([w,h])=>w>=320&&h>=120)""")
                    save(target,data)
                finally:
                    page.close()
        browser.close()

if __name__=='__main__':
    measure()
