"""Run V1 tool loop and self-check on artifact archives without actor market caches."""
import sys,time,hashlib
from concurrent.futures import ThreadPoolExecutor
from .sample import D,ROOT
from atomic import read,save
import agent_run as ar,agent_selfcheck as sc
from agent_harness import Harness,Workspace
from playwright.sync_api import BrowserType
from generate_kline_rubrics_llm import Services
from .generate import g

class Archive(Harness):
    def __init__(self,r,folder,q=None):
        self.t=r['run_id']
        self.path=(D/read(D/'inputs.json')[self.t]).resolve()
        root=next(a for a in self.path.parents if a.name=='artifacts')
        self.w=Workspace(root)
        self.w.paths={k:v for k,v in self.w.paths.items() if k!='manifest.json' and not k.startswith('evidence/')}
        self.w.index={k:v.stat().st_size for k,v in self.w.paths.items()}
        self.folder=folder
        folder.mkdir(parents=True,exist_ok=True)
        self.images,self.log=[],[]
        self.page=self.pw=None
        self.checks={}
        self.held=True
    def use(self,c):
        if c['tool']=='verify':
            return dict(files=self.w.index,note='历史包只核验已交付文件，缺行情缓存和最终答复不可直接扣分。')
        if c['tool'] in ('market','replay','qc','overlap'):return {'error':'没有冻结工作区缓存'}
        self.held=False
        try:return super().use(c)
        finally:self.held=True

def score(key):
    path=D/'new'/f'{key}.json'
    data=read(path)
    if not data['draft']:return key
    rules={'objective':[],'subjective':[]}
    for r in data['draft']['criteria']:
        rules['subjective' if r['dimension']=='visual' else 'objective'].append(r['item']+'。'+r['anchors'])
    q=dict(id=key,query=(D/'queries'/f'{key}.txt').read_text(),agentSpec=rules)
    page=D/read(D/'inputs.json')[key]
    root=next(a for a in page.parents if a.name=='artifacts')
    job=q,dict(run_id=key,pages=[str(page.relative_to(root))])
    folder=ar.HOME/'runs'/key
    if ar.run(job):return key
    sc.challenge(job)
    rows=read(folder/'decision.json')['rows']
    for i,(why,e) in read(folder/'self.json')['findings'].items():rows[int(i)-1]=[0,why,e]
    save(D/'scores'/f'{key}.json',dict(terms=rules['objective']+rules['subjective'],rows=rows))
    print('scored',key,flush=True)

if __name__=='__main__':
    config=dict(x.strip().split('=',1) for x in (ROOT.parent/'model_config').read_text(encoding='utf-8-sig').splitlines() if x.strip() and not x.strip().startswith('#'))
    ar.atomic.client=Services(config['model_url'].rstrip('/'),config['model_key'],'','')
    launch=BrowserType.launch
    BrowserType.launch=lambda self,**kw:launch(self,**{k:v for k,v in kw.items() if k!='channel'})
    for m in (ar,sc):
        m.HOME=D/'judge'
        m.Harness=Archive
    ar.GUIDE=ar.GUIDE[:ar.GUIDE.index('verify()取')]+'verify()核对交付文件列表。无行情缓存，不用market、replay、qc。缺最终回复不能证明遗漏。\n'+ar.GUIDE[ar.GUIDE.index('以下工具真实操作'):]
    remaining=set(read(D/'inputs.json'))
    with ThreadPoolExecutor(6) as pool:
        tasks=[]
        for _ in range(300):
            for key in sorted(remaining):
                if (D/'new'/f'{key}.json').exists():
                    tasks.append(pool.submit(score,key))
                    remaining.remove(key)
            if not remaining:break
            time.sleep(4)
        for f in tasks:
            if f.result():print('failed',f.result())
