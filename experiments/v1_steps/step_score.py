"""Isolated V1 replay with local Chromium and the project gateway."""
import sys
from playwright.sync_api import BrowserType
from .step_trial import D,F,QS,ROOT,read,save,ThreadPoolExecutor,ask,atomic
from rollout.experiment import DATA
import kline.legacy.p0_market as p0_market,kline.legacy.p0_browser as p0_browser,kline.legacy.p0_check as p0_check,kline.legacy.p0_indicators as p0_indicators,kline.agent.agent_harness as agent_harness,kline.agent.agent_run as agent_run,kline.agent.agent_selfcheck as agent_selfcheck
P=D/'evidence'
jobs=[q for q in read(ROOT/'examples/debug_set.json') if q['id'] in QS]
for m in (agent_harness,p0_market,p0_check,p0_browser):
    m.DATA=DATA
    m.OUT=P
p0_browser.OUT=P/'browser'
launch=BrowserType.launch
def chromium(self,**kwargs):
    kwargs.pop('channel',None)
    return launch(self,**kwargs)
BrowserType.launch=chromium

def prepare(q):
    p0_market.prepare(q)
    p0_browser.batch(q)
    for r in q['runs']:
        p0_check.check(q,r)
        name=r['run_id']+'.json'
        c=read(P/'checks'/name)
        c['actions']['initial']['display']=read(P/'browser'/name)['states']['initial']['text']
        save(P/'indicators'/name,p0_indicators.indicators(read(P/'market'/name),c))
if __name__=='__main__' and sys.argv[1]=='prepare':
    with ThreadPoolExecutor(3) as pool:list(pool.map(prepare,jobs))

def score(arm):
    import threading,time
    local=threading.local()
    def call(prompt,payload,images=()):
        start=time.time()
        obj,meta=ask(atomic.MODEL,prompt,dict(payload,image_order=[i for i,_ in images]),[b for _,b in images])
        local.calls.append(dict(**meta,seconds=time.time()-start))
        save(local.path,local.calls)
        return obj
    home=D/arm
    for m in [agent_run,agent_selfcheck]:
        m.HOME=home
        m.ask=call
    def one(job):
        q,r=job
        folder=home/'runs'/r['run_id']
        local.path=folder/'usage.json'
        local.calls=read(local.path) if local.path.exists() else []
        if agent_run.run(job):raise RuntimeError(r['run_id'])
        agent_selfcheck.challenge(job)
        rows=read(folder/'decision.json')['rows']
        for i,(why,e) in read(folder/'self.json')['findings'].items():
            rows[int(i)-1]=[0,why,e]
        save(folder/'merged.json',rows)
    pairs=[(dict(q,agentSpec=read(home/(q['id']+'.json'))),r) for q in jobs for r in q['runs']]
    with ThreadPoolExecutor(6) as pool:list(pool.map(one,pairs))
if __name__=='__main__' and sys.argv[1]!='prepare':
    score(sys.argv[1])
