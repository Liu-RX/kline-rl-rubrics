"""Offline structural and interaction checks for the compiled holdout report."""
from playwright.sync_api import sync_playwright
from .hold_dashboard import HOME,QS,build,load

def check():
    build()
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        p=b.new_page(offline=True,viewport={'width':1440,'height':1000})
        errors=[]
        p.on('pageerror',lambda error:errors.append(str(error)))
        p.goto((HOME/'index.html').as_uri())
        p.set_default_timeout(5000)
        assert p.locator('nav button').count()==8
        for i,q in enumerate(QS):
            p.locator('nav button').nth(i).click()
            n=len(load(HOME/'B'/(q+'__r01')/'criteria.json')['items'])
            assert p.locator('#matrix tbody tr').count()==n
            assert p.locator('.cell').count()==5*n
            for j in range(5):
                p.locator('.card button').nth(j).click()
                assert p.locator('dialog').is_visible()
                p.keyboard.press('Escape')
            for j in (0,1,4):
                p.locator('.cell').nth(j).click()
                assert p.locator('dialog .evidence').count()==(3 if j<2 else 1)
                p.keyboard.press('Escape')
            assert p.evaluate('Array.from(document.querySelectorAll(".card img")).every(x=>x.naturalWidth>0)')
            p.locator('#filters button').nth(1).click()
            p.locator('#mode').select_option(index=2)
            p.locator('#mode').select_option(index=1)
            if not i:
                p.locator('#mode').select_option(index=0)
                p.locator('#filters button').first.click()
                p.screenshot(path=HOME/'preview.png')
        p.locator('header button').click()
        assert p.locator('#body table').count()==2
        p.keyboard.press('Escape')
        p.set_viewport_size(dict(width=390,height=860))
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert not errors,errors
        b.close()
    print('Verified 40 deliveries, 8 matrices, 24 score details, summary and mobile width.')

if __name__=='__main__':check()
