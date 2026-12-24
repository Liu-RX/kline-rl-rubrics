"""Replay independent controls ignored by button/gesture probes."""
from playwright.sync_api import sync_playwright,Error
from rollout.challenge import start
from rollout.interaction_replay import state
from .step_trial import D,F,QS,save,ThreadPoolExecutor

def test_case(case):
    dest=D/'controls'/case.name
    dest.mkdir(parents=True,exist_ok=True)
    results=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        p=start(browser,case/'submission')
        els=p.locator('input:not([type=hidden],[type=button]),select,[role=slider],[role=tab],textarea')
        for i in range(els.count()):
            p.reload()
            p.wait_for_timeout(330)
            el=els.nth(i)
            row=dict(index=i)
            results.append(row)
            try:
                p.set_default_timeout(1300)
                kind=el.evaluate('e=>e.type||e.getAttribute("role")')
                row.update(kind=kind,label=el.evaluate('e=>e.id||e.title||e.placeholder'),before=state(p))
                if kind in ('radio','checkbox'):
                    el.evaluate('e=>e.click()')
                elif kind=='date':
                    val=el.evaluate('e=>e.value==e.min?e.max:e.min')
                    if val:el.fill(val)
                    else:el.press('ArrowDown')
                    el.press('Tab')
                elif kind=='select-one':
                    el.select_option(index=el.evaluate('e=>(e.selectedIndex+1)%e.options.length'))
                elif kind in ('range','slider'):
                    el.press('ArrowLeft')
                    el.press('ArrowRight')
                    el.press('ArrowRight')
                elif kind=='tab':el.click()
                else:
                    el.focus()
                    el.press('ArrowDown')
                    el.press('Enter')
                row['after']=state(p)
                p.screenshot(path=dest/f'{i}.png')
            except Error as e:row['error']=str(e)[:120]
        browser.close()
    save(dest/'controls.json',results)
if __name__=='__main__':
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(test_case,[c for q in QS for c in (F/'B').glob(q+'__*')]))
