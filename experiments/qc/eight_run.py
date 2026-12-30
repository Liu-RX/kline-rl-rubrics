"""Fresh query generation and blinded archive evaluation of both regression cohorts."""
import sys,time,traceback,os
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from pathlib import Path
from kline.generation.kline_qc_coverage import resolve_plan
from .crossover import HOME,ROOT,current,setup,read,save
from . import full_agent as api

OUT=HOME/'eight'
MODEL='gemini-3.8-flash'

def prepare():
    manifest={}
    for key in 'h03 n11 n04 h09 h17 h18'.split():
        spec=read(api.OUT/'rules'/(key+'.json'))
        manifest[key]=dict(q=key,path=str(api.jobs[key][1]),query=spec['query'])
    for key,p in read(HOME/'manifest.json').items():
        manifest[key]=dict(q=p['q'],path=p['path'],query=(HOME/'queries'/(p['q']+'.txt')).read_text())
    save(OUT/'pages.json',manifest)
    save(OUT/'inputs.json',{k:v['path'] for k,v in manifest.items()})
    return {p['q']:p['query'] for p in manifest.values()}

def generate(item):
    q,query=item
    path=OUT/'queries'/(q+'.txt')
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(query)
    out=OUT/'rules'/(q+'.json')
    if out.exists():
        existing=read(out)
        assert existing['query']==query
        if existing['reward'].get('atoms'):
            resolve_plan(existing['reward'])
            return
        # Old cached entries must be recompiled before the agent sees them.
        from kline.generation.rubric_atoms import PROMPT,request,compile_atoms,agent_spec
        api.worker.key,api.worker.seq=q,0
        configure()
        office=existing['office']
        atoms=compile_atoms(office,existing['reward'],api.ask(PROMPT,request(query,office)))
        existing['reward']['atoms']=atoms
        existing['agentSpec']=agent_spec(atoms)
        save(out,existing)
        return
    cards={x['id']:x for x in read(ROOT/'resources/kline_rubric_knowledge.json')['cards']}
    args=SimpleNamespace(models=[MODEL],atomic=True,model_max=10,serper_max=0,max_tokens=16384,timeout=150)
    prompts=read(ROOT/'resources/kline_rubric_prompts.json')
    for stage in ('decompose','draft','draft_revision'):
        prompts[stage]+=' 严格局限题面，未要求比较收益类型时完全省略含息收益与价格收益的比较，连否定举例或说明也不要。'
    for attempt in range(2):
        office,reward,trace=current.generate(path,setup(),args,cards,prompts)
        save(OUT/'traces'/f'{q}-{time.time_ns()}.json',trace)
        if office:break
        print('retry',q,flush=True)
    if not office:raise ValueError(q)
    from kline.generation.rubric_atoms import agent_spec
    spec=agent_spec(reward['atoms'])
    assert len(reward['human_review'])==8
    save(out,dict(id=q,query=query,agentSpec=spec,reward=reward,office=office))
    print('ready',q,len(spec['objective']),len(spec['subjective']),flush=True)

if __name__=='__main__' and sys.argv[1]=='generate':
    with ThreadPoolExecutor(7) as pool:list(pool.map(generate,prepare().items()))

def configure():
    api.model=api.ar.atomic.MODEL=MODEL
    api.home=OUT
    api.client=setup()

def agents():
    pages=read(OUT/'pages.json')
    pending=[k for k in pages if not (OUT/'initial'/(k+'.json')).exists()]
    if not pending:return
    from .full_agent import ar,sc,archive
    configure()
    archive.D=OUT
    class Live(api.Live):
        def use(self,c):
            return archive.Archive.use(self,c)
    for m in ar,sc:
        m.Harness=Live
        m.HOME=OUT
        m.ask=api.ask
    note=' 仅核验归档交付。缺行情缓存、最终回复、时点不能证明未作答或造假，不凭知识截止日期推断。未发现具体反证不扣，同一根因只扣一次。不同计算口径先核实说明和日期范围，不得直接判矛盾。'
    if all(p.get('delivery') for p in read(OUT/'pages.json').values()):
        note=' 以verify的最终回复与完整交付目录核对文件要求，不能仅凭HTML缺失判定整个任务漏交。无可信时点不得猜造假。'
    ar.GUIDE=ar.GUIDE[:ar.GUIDE.index('verify()取')]+'verify()列出交付文件。'+ar.GUIDE[ar.GUIDE.index('以下工具真实操作'):]+note
    sc.DECIDE+=note
    def one(k):
        p=pages[k]
        api.worker.key,api.worker.seq=k,0
        q=read(OUT/'rules'/(p['q']+'.json'))
        job=q,dict(run_id=k,pages=[Path(p['path']).name],delivery=p.get('delivery'))
        folder=OUT/'runs'/k
        for i in range(2):
            try:
                if ar.run(job):raise ValueError('agent failed')
                sc.challenge(job)
                rows=read(folder/'decision.json')['rows']
                for j,(why,e) in read(folder/'self.json')['findings'].items():
                    rows[int(j)-1]=[0,why,e,'self']
                save(OUT/'initial'/(k+'.json'),dict(rows=rows))
                print('done',k)
                return
            except Exception:
                if i:raise
                traceback.print_exc()
    api.ui.submit(api.start).result()
    try:
        with ThreadPoolExecutor(int(os.getenv("QC_AGENT_WORKERS",8))) as pool:
            fs=[]
            while pending:
                for k in pending.copy():
                    if (OUT/'rules'/(pages[k]['q']+'.json')).exists():
                        fs.append(pool.submit(one,k))
                        pending.remove(k)
                if not (OUT/'generating').exists():break
                time.sleep(3)
            for f in fs:f.result()
            if pending:raise ValueError(pending)
    finally:api.ui.submit(api.stop).result()

if __name__=='__main__' and sys.argv[1]=='agent':agents()

def stage(mode, keys=None):
    from .restored import live
    configure()
    pages=read(OUT/'pages.json')
    api.home=OUT/mode
    source='initial' if mode=='visual' else 'visual/results'
    waiting='judging' if mode=='visual' else 'inspecting'
    def one(k):
        p=pages[k]
        api.worker.key,api.worker.seq=k,0
        q=read(OUT/'rules'/(p['q']+'.json'))
        from .delivery import contextual
        ask=contextual(api.ask,p)
        obj=q['agentSpec']['objective']
        visual=q['agentSpec']['subjective'] or ['主图绘制及可读性']
        for i in range(2):
            try:
                if mode=='visual':
                    rows=read(OUT/'initial'/(k+'.json'))['rows'][:len(obj)]
                    r=live(ask,api.home,k,q['query'],visual,rows,OUT/'runs'/k,p['path'],complete_views=True,
                           evidence_plan=resolve_plan(q['reward']),context_hash=p.get('fingerprint',''))
                else:
                    from .mandatory import finish
                    r=finish(ask,OUT/'visual',k,q['query'],q['reward']['human_review'],obj,
                             read(OUT/'visual/results'/(k+'.json')))
                    from kline.scoring.formal_reward import finalize
                    kw={}
                    if os.getenv('QC_TRIO_LAUNCH'):
                        from .trio_prefetch import once
                        kw['prepared_impact']=once(p['path'],q['query'],api.home/'impact'/k,ask,p['fingerprint'])
                    r=finalize(r,p['path'],q['query'],api.home/'impact'/k,ask,**kw,
                               atoms=q['reward']['atoms'],archive=True,supplemental=not os.getenv('QC_DEFER_REVIEW'),
                               visual_rows=read(OUT/'initial'/(k+'.json'))['rows'][len(obj):],
                               shot_folder=OUT/'visual/supplement'/k,agent_folder=OUT/'runs'/k)
                save(api.home/'results'/(k+'.json'),r)
                print('done',mode,k,round(r['score'],4))
                return
            except Exception:
                traceback.print_exc()
                if i:raise
    pending=[k for k in (pages if keys is None else keys) if not (api.home/'results'/(k+'.json')).exists()]
    with ThreadPoolExecutor(int(os.getenv("QC_STAGE_WORKERS",5))) as pool:
        fs=[]
        while pending:
            producing=(OUT/waiting).exists()
            for k in pending.copy():
                if (OUT/source/(k+'.json')).exists():
                    fs.append(pool.submit(one,k))
                    pending.remove(k)
            if not producing or not pending:break
            time.sleep(.2)
        for f in fs:f.result()
        if pending:raise ValueError(pending)

if __name__=='__main__' and sys.argv[1] in ('visual','final'):stage(sys.argv[1])

def fixed():
    """Secondary paired control with the archived visual evidence held constant."""
    from .mandatory import finish
    import shutil
    configure()
    archive=HOME/'restored/old'
    api.home=OUT/'fixed'
    def run(f):
        key=f.stem
        dest=api.home/'results'/f.name
        if dest.exists():return
        api.worker.key,api.worker.seq=key,0
        task=read(api.OUT/'rules'/f.name)
        checks=read(OUT/'rules'/f.name)['reward']['human_review']
        shutil.copytree(archive/'supplement'/key,api.home/'supplement'/key,dirs_exist_ok=True)
        r=finish(api.ask,api.home,key,task['query'],checks,task['agentSpec']['objective'],read(f))
        save(dest,r)
        print('done fixed',key)
    with ThreadPoolExecutor(3) as pool:list(pool.map(run,sorted((archive/'results').glob('*.json'))))

if __name__=='__main__' and sys.argv[1]=='fixed':fixed()
