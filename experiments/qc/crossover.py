"""Same-query blocked generation and archived delivery evaluation."""
from .human_pairs import HOME as SOURCE, ROOT, pairs, read, save
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import subprocess,sys,importlib.util,hashlib,random
import kline.generation.generate_kline_rubrics_llm as current

HOME=SOURCE.parent/'crossover'
BASE='4ea17c7'
def setup():
    config=dict(x.strip().split('=',1) for x in (ROOT.parent/'model_config').read_text(encoding='utf-8-sig').splitlines() if x.strip().startswith('model_'))
    return current.Services(config['model_url'].rstrip('/'),config['model_key'],'','')

def freeze():
    paths=read(SOURCE/'inputs.json')
    out={}
    for i in (3,7,13,14,28,31):
        p=pairs()[i]
        ids=sorted([p['pass_id'],p['fail_id']])
        a,b=[(SOURCE/'samples'/k/'query.txt').read_text().strip() for k in ids]
        assert a==b and all(Path(paths[k]).exists() for k in ids)
        q='q%02d'%i
        f=HOME/'queries'/f'{q}.txt'
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text(a)
        for k in ids:
            out[hashlib.sha256(k.encode()).hexdigest()[:10]]=dict(q=q,k=k,path=paths[k])
    save(HOME/'manifest.json',out)

def generate():
    freeze()
    for f in ['generate_kline_rubrics_llm.py','kline_rubric_knowledge.json','kline_rubric_prompts.json']:
        (HOME/f).write_bytes(subprocess.check_output(['git','show',BASE+':'+f]))
    mod=importlib.util.spec_from_file_location('baseline',HOME/'generate_kline_rubrics_llm.py')
    old=sys.modules['baseline']=importlib.util.module_from_spec(mod)
    from kline.generation import generate_kline_rubrics
    from unittest.mock import patch
    with patch.dict(sys.modules,generate_kline_rubrics=generate_kline_rubrics):
        mod.loader.exec_module(old)
    def one(job):
        arm,path=job
        out=HOME/arm/'rules'/(path.stem+'.json')
        if out.exists():return
        retry=sys.argv[1]=='retry'
        tracepath=out.with_suffix('.trace.json')
        if retry and not tracepath.exists():return
        gen,root=(old,HOME) if arm=='A' else (current,ROOT/'resources')
        args=SimpleNamespace(models=['gemini-3.8-flash'],model_max=7,serper_max=0,max_tokens=16384,timeout=180)
        cards={x['id']:x for x in read(root/'kline_rubric_knowledge.json')['cards']}
        prompts=read(root/'kline_rubric_prompts.json')
        if retry:
            save(out.with_suffix('.first.json'),read(tracepath))
            for stage in ('decompose','draft','draft_revision'):
                prompts[stage]+=' 严格局限题面，未要求比较收益类型时完全省略含息收益与价格收益的比较，连否定举例或说明也不要。'
        office,reward,trace=gen.generate(path,setup(),args,cards,prompts)
        save(out.with_suffix('.trace.json'),trace)
        if not office:
            print(arm,path.stem,'failed',len(trace['calls']));return
        dims={r['office_index']:r['dimension'] for r in reward['items']}
        items=office['rubrics_optimized']
        order=sorted(range(len(items)),key=lambda i:dims.get(i)=='visual')
        spec=dict(objective=[],subjective=[])
        for i in order:
            r=items[i]
            spec['subjective' if dims.get(i)=='visual' else 'objective'].append(r['item']+'。'+r['anchors'])
        save(out,dict(id=path.stem,query=path.read_text(),agentSpec=spec,dims=[dims.get(i,'delivery') for i in order],reward=reward))
        print(arm,path.stem,len(items),len(spec['subjective']))
    jobs=[(a,p) for p in sorted((HOME/'queries').glob('*.txt')) for a in 'AB']
    with ThreadPoolExecutor(6) as pool:list(pool.map(one,jobs))

if __name__=='__main__' and sys.argv[1] in ('generate','retry'):generate()

CALIBRATION=""" 按以下通用口径复核全部截图。优先常规桌面及题设要求的实际操作，未要求移动适配时仅在480px出现的现象不扣。按完整视图和交互视图分别检查文字、标记、坐标、图形间是否互相覆盖、缺字或模糊。逐项指出实际丢失或受影响的读数。区分标记引线接触和文字底色覆盖、静态遮挡和短暂浮层、真实失焦与图片压缩。固定信息区能提供同等读数即可。允许多种自洽配色、空心和中性量柱。不得把未触发的操作当成缺失。仅在原有规则范围内扣分。"""

def evaluate():
    from . import full_agent as api
    from .full_agent import ar,sc,archive
    from kline.scoring.visual_pass import grade
    import time,traceback
    api.model=ar.atomic.MODEL='gemini-3.8-flash'
    api.client=setup()
    api.home=archive.D=ar.HOME=sc.HOME=HOME
    pages=read(HOME/'manifest.json')
    jobs={arm+k:p for k,p in pages.items() for arm in 'ABCD'}
    save(HOME/'inputs.json',{k:p['path'] for k,p in jobs.items()})
    class Live(api.Live):
        def use(self,c):
            return archive.Archive.use(self,c)
    for m in ar,sc:
        m.Harness=Live
        m.ask=api.ask
    note=' 仅核验归档交付。缺行情缓存、最终回复、时点不能证明未作答或造假，不凭知识截止日期推断。未发现具体反证不扣，同一根因只扣一次。'
    ar.GUIDE=ar.GUIDE[:ar.GUIDE.index('verify()取')]+'verify()列出交付文件。'+ar.GUIDE[ar.GUIDE.index('以下工具真实操作'):]+note
    sc.DECIDE+=note
    def spec(k):return HOME/('B' if k[0] in 'CD' else k[0])/'rules'/(jobs[k]['q']+'.json')
    def score(k):
        p=jobs[k]
        q=read(spec(k))
        api.worker.key,api.worker.seq=k,0
        folder=HOME/'runs'/k
        dest=HOME/'results'/(k+'.json')
        if dest.exists():return
        if k[0] in 'CD':
            src=SOURCE/'evidence'/p['k']
            shots=read(src/'primary.json')['shots']
            events=[dict(id=s['id'],call=s['action'],result=dict(image=s['action']['shot']+'.jpg',review_only=s['hints'])) for s in shots]
            visual=q['agentSpec']['subjective']
            if not visual:
                save(dest,dict(rows=[],shots=[]));return
            def judge(prompt,payload,imgs):
                return api.ask(prompt+' 逐图核对hints，几何相交不一定遮挡，仅按题面及逐题规则判分。narrow为480px，wheel为缩放，panRest为拖动，priceL/R为悬停。'+(CALIBRATION if k[0]=='D' else ''),payload,imgs)
            grade(judge,q['query'],dict(enumerate(visual,1)),events,src,[],len(visual),dest)
        else:
            job=q,dict(run_id=k,pages=[Path(p['path']).name])
            if ar.run(job):raise ValueError('judge failed')
            sc.challenge(job)
            rows=read(folder/'decision.json')['rows']
            for i,(why,e) in read(folder/'self.json')['findings'].items():
                rows[int(i)-1]=[0,why,e,'self']
            save(dest,dict(rows=rows))
        print('done',k)
    def task(k):
        for i in range(2):
            try:return score(k)
            except Exception:traceback.print_exc()
        raise RuntimeError(k)
    api.ui.submit(api.start).result()
    try:
        with ThreadPoolExecutor(8) as pool:
            pending=[k for k in jobs if k[0] in (sys.argv[2] if len(sys.argv)>2 else 'ABCD')]
            random.Random(42).shuffle(pending)
            futures=[]
            while pending:
                for k in pending.copy():
                    if spec(k).exists():
                        futures.append(pool.submit(task,k))
                        pending.remove(k)
                if not (HOME/'generating').exists():break
                time.sleep(3)
            for f in futures:f.result()
            if pending:raise RuntimeError(pending)
    finally:api.ui.submit(api.stop).result()
if __name__=='__main__' and sys.argv[1]=='evaluate':
    if sys.argv[2:]==['E']:
        from .restore_run import evaluate as restored_evaluate
        restored_evaluate('new')
    else:
        evaluate()
