"""Re-adjudicate every frozen dossier, without reading any labels."""
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from .sealed50 import OUT,run,read
from .real50 import save
from kline.scoring.formal_reward import adjudicate,review_losses
from kline.scoring.finance_tool import audit,load
from .browser_budget import limited

@limited
def visible_text(k,path):
    from playwright.sync_api import sync_playwright
    cache=OUT/'recheck'/(k+'.json')
    if cache.exists():return read(cache)['visible']
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        page=b.new_page(viewport=dict(width=1440,height=960),service_workers='block')
        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith('file:') else r.abort())
        page.add_init_script(path=str(Path(__file__).with_name('impact.js')))
        page.goto(Path(path).resolve().as_uri())
        body=page.locator('body').inner_text()
        b.close()
    save(cache,dict(visible=body))
    return body

def update(k):
    f=k+'.json'
    dest=OUT/'revised/results'/f
    if dest.exists():return
    p=read(OUT/'pages.json')[k]
    d=read(OUT/'final/results'/f)
    spec=read(OUT/'rules'/f)
    impact=d['impact']
    old=impact.get('finance',{}).get('findings',[])
    fresh=audit(load(p['path']),p['query'],visible_text(k,p['path']))
    impact['findings']=[a for a in impact['findings'] if a not in old]+fresh['findings']
    impact['finance']=fresh
    base={name:d[name] for name in ('objectiveTerms','visualWeight','rules','shots','groups','proposals','mandatory','baseline')}
    base.update(d['preReview'])
    obj=len(d['objective'])
    visual=read(OUT/'initial'/f)['rows'][obj:]
    run.api.worker.key,run.api.worker.seq=k,0
    for trial in range(3):
        try:
            result=review_losses(adjudicate(base,impact),spec['reward']['atoms'],visual,p['query'],run.api.ask,
                                 OUT/'visual/supplement'/k,OUT/'runs'/k,archive=True)
            save(dest,result)
            print('reviewed',k,d['score'],result['score'],flush=True)
            return
        except Exception as exc:
            print('retry',k,type(exc).__name__,flush=True)
            if trial==2:raise

if __name__=='__main__':
    run.OUT=OUT
    run.configure()
    run.api.home=OUT/'revised'
    waiting=set(read(OUT/'pages.json'))
    with ThreadPoolExecutor(24) as pool:
        jobs=[]
        while waiting:
            for k in waiting.copy():
                if (OUT/'final/results'/(k+'.json')).exists():
                    jobs.append(pool.submit(update,k))
                    waiting.remove(k)
            if waiting:
                if not (OUT/'inspecting').exists():break
                time.sleep(4)
        for j in jobs:j.result()
    if waiting:raise ValueError('missing dossiers',waiting)
