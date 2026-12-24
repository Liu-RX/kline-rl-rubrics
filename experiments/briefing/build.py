"""Build portable offline HTML and verify the printable 16:9 layout."""
from pathlib import Path
import base64
from playwright.sync_api import sync_playwright
here=Path(__file__).resolve().parent
root=here.parents[1]
output=root.parent/'K线Rubrics两日实验复盘.html'
shot=root/'evaluation/v2/steps/check.png'
output.write_text((here/'brief.html').read_text().replace('{{SHOT}}',base64.b64encode(shot.read_bytes()).decode()))
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    page=browser.new_page(viewport={'width':1440,'height':866},offline=True)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(output.as_uri())
    page.wait_for_timeout(200)
    for i in range(page.locator('section').count()):
        page.wait_for_selector(f'section:nth-child({i+1}).on')
        gap=page.locator('.on').evaluate('s=>s.querySelector("footer").offsetTop-Math.max(...Array.from(s.children).slice(0,-1).map(x=>x.offsetTop+x.offsetHeight))')
        print(i+1,gap)
        if gap<8:errors.append(f'footer overlap on {i+1}')
        page.screenshot(path=f'/tmp/kbrief{i}.png')
        page.keyboard.press('ArrowRight')
    page.click('#menu')
    page.locator('dialog>button').first.click()
    page.wait_for_selector('section:first-child.on')
    assert page.locator('img').evaluate('e=>e.naturalWidth')>0
    page.pdf(path=output.with_suffix('.pdf'),prefer_css_page_size=True,print_background=True)
    browser.close()
    assert not errors,errors
