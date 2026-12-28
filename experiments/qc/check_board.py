"""Check every local link and exercise the dashboard without network access."""
from .merge_run import ROOT,read
from playwright.sync_api import sync_playwright
from urllib.parse import unquote

def check():
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        page=b.new_page(viewport={'width':1440,'height':900})
        errors=[]
        page.on("pageerror",lambda exc:errors.append(str(exc)))
        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith('file:///') else r.abort())
        page.goto((ROOT/'index.html').as_uri(),wait_until='domcontentloaded')
        assert page.locator('#num').inner_text()=='62 份'
        page.locator('#filter').select_option('gain')
        assert page.locator('#pick option').count()
        page.locator('#next').click()
        page.locator('#filter').select_option('pass')
        assert page.locator('#num').inner_text()=='6 份'
        page.locator('#listing summary').click()
        button=page.locator('#scores button').first
        key=button.get_attribute('data-key')
        button.click()
        assert page.locator('#pick').input_value()==key
        page.set_viewport_size({'width':390,'height':800})
        assert page.evaluate('document.documentElement.scrollWidth')==390
        assert not errors,errors
        b.close()
    for p in read(ROOT/'pages.json').values():
        for path in [p['product'],p['rules'],p['ledger'],p['before'],p['old'],p['visual'],p['delivery'],*p['ranges'],
                     *(x['image'] for xs in p['reviews'].values() for x in xs)]:
            if path:assert (ROOT/unquote(path)).is_file(),path
    print('Verified navigation, viewport and assets')
if __name__=='__main__':check()
