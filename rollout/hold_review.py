"""Run a single isolated post-judgment process for a frozen holdout arm."""
import sys,time,traceback,hashlib
from concurrent.futures import ThreadPoolExecutor
from .holdout import HOME,load,write

def configure(arm):
    assert arm in ('B','R','S')
    from . import experiment
    folder=HOME/'reviews'/arm
    folder.mkdir(exist_ok=True,parents=True)
    target=folder/'B'
    if not target.exists():target.symlink_to(HOME/arm,target_is_directory=True)
    verified=folder/'verified'
    verified.mkdir(exist_ok=True)
    if not (verified/'B').is_symlink():(verified/'B').symlink_to(HOME/'verified'/arm,target_is_directory=True)
    experiment.OUT=folder
    return sorted(target.glob('k*'))

def review(arm):
    cases=configure(arm)
    from . import challenge as c, interaction_replay as ui, boundary, action_review, referee, surface, paint
    from playwright.sync_api import sync_playwright
    def worker(part):
        with sync_playwright() as pw:
            b=pw.chromium.launch()
            for d in part:
                dest=c.BASE/d.name
                dest.mkdir(parents=True,exist_ok=True)
                try:
                    for name,digest in load(d/'hashes.json').items():
                        assert hashlib.sha256((d/'submission'/name).read_bytes()).hexdigest()==digest
                    if not (dest/'initial.json').exists():
                        p=c.start(b,d/'submission')
                        p.screenshot(path=dest/'first.png')
                        text=p.locator('body').inner_text()
                        c.write(dest/'initial.json',dict(page=text if len(text)<=4000 else text[:3000]+'\n[中间省略，不可判缺日]\n'+text[-1000:],
                            dimensions=p.locator('canvas').evaluate_all('xs=>xs.map(e=>[e.width,e.height,e.clientWidth,e.clientHeight])')))
                        p.context.close()
                    ui.probe(b,d)
                    boundary.probe(b,d)
                    print('captured',d.name,flush=True)
                    pool.submit(ai,d)
                except Exception:traceback.print_exc()
            b.close()
    def ai(d):
        for fn in (c.review,referee.referee,surface.extract,paint.inspect,action_review.check):
            for n in range(2):
                try:
                    fn(d)
                    break
                except Exception as exc:
                    print('retry',d.name,fn.__module__,type(exc).__name__,flush=True)
                    if n: return
                    time.sleep(2)
        print('complete',d.name,flush=True)
    with ThreadPoolExecutor(4) as pool, ThreadPoolExecutor(3) as browser:
        list(browser.map(worker,[cases[i::3] for i in range(3)]))

def merge(arm):
    cases=configure(arm)
    from .recover import BASE,stages
    for d in cases:
        assert (BASE/d.name/'ui.json').exists(),d.name
        stages(d)

if __name__=='__main__':
    (merge if 'merge' in sys.argv else review)(sys.argv[1])
