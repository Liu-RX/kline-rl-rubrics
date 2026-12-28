"""One process per stage and arm. Both consume the shared immutable rules folder."""
import os,sys,time
from . import merge_run as batch
from .merge_run import read,run,ThreadPoolExecutor,save
from .next100_prepare import D
from .full_agent import Services

CONFIG={'A':('gemini-3.8-flash','low','model_config'),
        'B':('gemini-4-neon','high','gemini_model_config')}

def configure(arm):
    model,effort,filename=CONFIG[arm]
    root=D/arm
    batch.OUT=run.OUT=root
    run.MODEL=model
    run.api.reasoning_effort=effort
    cfg=dict(l.strip().split('=',1) for l in (run.ROOT.parent/filename).read_text(encoding='utf-8-sig').splitlines()
             if l.strip().startswith('model_'))
    run.setup=lambda:Services(cfg['model_url'].rstrip('/'),cfg['model_key'],'','')
    run.configure()
    assert run.api.model==model and run.api.ar.atomic.MODEL==model
    os.environ.update(QC_DEFER_REVIEW='1',KLINE_V28='ABC',QC_OUTPUT_LIMIT='65536',
                      QC_REQUEST_TIMEOUT='1200' if arm=='B' else '200')
    original=run.api.ask
    def ask(prompt,payload,images=()):
        for n in range(3):
            try:return original(prompt,payload,images)
            except (OSError,TimeoutError) as e:
                if n==2:raise
                print('transport',run.api.worker.key,n,type(e).__name__,flush=True)
                time.sleep(5*(n+1))
    run.api.ask=ask

def main(arm,stage):
    pages=read(D/'pages.json')
    assert len(pages)==100
    if stage=='generate':
        assert arm=='shared'
        run.OUT=D
        with ThreadPoolExecutor(45) as pool:
            list(pool.map(run.generate,[(k,p['query']) for k,p in pages.items()]))
        return
    assert arm in CONFIG and read(D/arm/'pages.json')==pages
    configure(arm)
    if stage=='pack':
        from . import fresh_space
        fresh_space.D=D/arm
        while (fresh_space.D/'inspecting').exists():
            fresh_space.pack()
            time.sleep(25)
        fresh_space.pack()
        return
    if stage=='check':
        from .delivery import load
        for k,p in pages.items():
            load(p)
            assert read(D/'rules'/(k+'.json'))['query']==p['query']
            assert read(D/arm/'runs'/k/'decision.json')['model']==CONFIG[arm][0]
            result=read(D/arm/'reviewed/results'/(k+'.json'))
            assert set(result['visualDelta'])==set('ABC')
            assert not result['impact'].get('error'),k
        return
    batch.main(stage)
if __name__=='__main__':main(*sys.argv[1:])
