"""Run V1 tool loop and self-check on artifact archives without actor market caches."""
import sys,time
from concurrent.futures import ThreadPoolExecutor
from .sample import D,ROOT
from kline.scoring.atomic import read,save
import kline.agent.agent_run as ar,kline.agent.agent_selfcheck as sc
from kline.agent.agent_harness import Harness,Workspace
from playwright.sync_api import BrowserType
from kline.generation.generate_kline_rubrics_llm import Services
import kline.generation.generate_kline_rubrics_llm as g

class Archive(Harness):
    def __init__(self,r,folder,q=None):
        self.t=r['run_id']
        self.path=(D/read(D/'inputs.json')[self.t]).resolve()
        root=self.path.parent
        self.w=Workspace(root)
        self.w.paths={k:v for k,v in self.w.paths.items() if v.suffix.lower() in ('.html','.htm','.js','.css','.csv','.json','.md') and v.name.lower() not in {'manifest.json','trajectory.json','source_provenance.json','screening.json','index.json','agents.md','tools.md','identity.md','soul.md','heartbeat.md','user.md'} and not any(part.startswith('.') or part in ('evidence','memory') for part in v.relative_to(root).parts)}
        self.w.paths[self.path.name]=self.path
        self.w.index={k:v.stat().st_size for k,v in self.w.paths.items()}
        if r.get('delivery'):
            from experiments.qc.delivery import load
            self.w=load(dict(delivery=r['delivery'],path=str(self.path),query=q['query']))
        self.folder=folder
        folder.mkdir(parents=True,exist_ok=True)
        self.images,self.log=[],[]
        self.page=self.pw=None
        self.checks={}
        self.held=True
    def use(self,c):
        if c['tool']=='verify':
            if hasattr(self.w,'context'):return dict(files=self.w.index,**self.w.context())
            return dict(files=self.w.index,note='历史包只核验已交付文件，缺行情缓存和最终答复不可直接扣分。')
        if c['tool'] in ('market','replay','qc','overlap'):return {'error':'没有冻结工作区缓存'}
        self.held=False
        try:return super().use(c)
        finally:self.held=True

final = 'final' in sys.argv[1:]
def score(key):
    path=D/'new'/f'{key}.json'
    if final and (D/'fixed'/path.name).exists():
        path=D/'fixed'/path.name
    data=read(path)
    if not data['draft']:return key
    rules={'objective':[],'subjective':[]}
    criteria=data['draft']['criteria']
    if final:
        query=(D/'queries'/f'{key}.txt').read_text()
        cards={r['id']:r for r in read(ROOT/'resources/kline_rubric_knowledge.json')['cards']}
        office,reward=g.build_outputs(key,query,data['draft'],g.financial_checks(query,cards))
        save(D/'office'/path.name,office)
        dims={i['office_index']:i['dimension'] for i in reward['items']}
        criteria=[dict(r,dimension=dims.get(i,'delivery')) for i,r in enumerate(office['rubrics_optimized'])]
    for r in criteria:
        rules['subjective' if r['dimension']=='visual' else 'objective'].append(r['item']+'。'+r['anchors'])
    q=dict(id=key,query=(D/'queries'/f'{key}.txt').read_text(),agentSpec=rules)
    page=D/read(D/'inputs.json')[key]
    root=page.parent
    job=q,dict(run_id=key,pages=[str(page.relative_to(root))])
    folder=ar.HOME/'runs'/key
    if ar.run(job):return key
    sc.challenge(job)
    rows=read(folder/'decision.json')['rows']
    for i,(why,e) in read(folder/'self.json')['findings'].items():rows[int(i)-1]=[0,why,e]
    save(D/('clean' if final else 'scores')/f'{key}.json',dict(terms=rules['objective']+rules['subjective'],rows=rows))
    print('scored',key,flush=True)

if __name__=='__main__':
    config=dict(x.strip().split('=',1) for x in (ROOT.parent/'model_config').read_text(encoding='utf-8-sig').splitlines() if x.strip() and not x.strip().startswith('#'))
    ar.atomic.client=Services(config['model_url'].rstrip('/'),config['model_key'],'','')
    launch=BrowserType.launch
    BrowserType.launch=lambda self,**kw:launch(self,**{k:v for k,v in kw.items() if k!='channel'})
    for m in (ar,sc):
        m.HOME=D/('clean-judge' if final else 'judge')
        m.Harness=Archive
    ar.GUIDE=ar.GUIDE[:ar.GUIDE.index('verify()取')]+'verify()核对交付文件列表。无行情缓存，不用market、replay、qc。缺最终回复不能证明遗漏。\n'+ar.GUIDE[ar.GUIDE.index('以下工具真实操作'):]
    if final:
        note=' 历史归档未提供统一评测时点。禁止依据知识截止日或当前日期推断某年为未来、伪造或未披露。无原始行情不能臆断虚构；无最终回复不能推断未作答。'
        ar.GUIDE+=note
        sc.DECIDE+=note
    ar.GUIDE+=' 每条必须引用成功的真实工具编号，视觉项必须引用visualAllowedIds中的编号，不能引用有error的记录。'
    remaining=set(read(D/'inputs.json'))
    if 'only' in sys.argv:
        remaining &= set(sys.argv[sys.argv.index('only')+1:])
    if 'missing' in sys.argv:
        remaining={k for k in remaining if not (D/('clean' if final else 'scores')/f'{k}.json').exists()}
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
