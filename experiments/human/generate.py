import json,sys
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from .sample import ROOT,D
from kline.scoring.atomic import read,save
import kline.generation.generate_kline_rubrics_llm as g

def run(job, model='gemini-3.8-flash', guidance=''):
    arm,path=job
    dest=D/arm/(path.stem+'.json')
    if dest.exists() and read(dest)['draft']:return
    config=dict(x.strip().split('=',1) for x in (ROOT.parent/'model_config').read_text(encoding='utf-8-sig').splitlines() if x.strip() and not x.strip().startswith('#'))
    client=g.Services(config['model_url'].rstrip('/'),config['model_key'],'','')
    kb=read(D/'original.json' if arm=='old' else ROOT/'resources/kline_rubric_knowledge.json')
    args=SimpleNamespace(models=[model],model_max=7,serper_max=0,max_tokens=24576 if guidance else 8192,timeout=360 if guidance else 150)
    prompts=read(ROOT/'resources/kline_rubric_prompts.json')
    for stage in ('decompose','draft','draft_revision'):
        if prompts.get(stage):prompts[stage]+=guidance
    office,reward,trace=g.generate(path,client,args,{x['id']:x for x in kb['cards']},prompts)
    save(dest,dict(draft=trace.get('draft') if office else None,trace=trace))
    print(arm,path.stem,bool(office),str(trace.get('error',''))[:85],flush=True)

if __name__=='__main__':
    for q in read(ROOT/'examples/debug_set.json'):
        if q['id'] in ['kline_04','kline_05','kline_extra_K02','kline_02','kline_extra_K03']:
            (D/'queries'/(q['id']+'.txt')).write_text(q['query'])
    if not (D/'original.json').exists():
        import subprocess
        (D/'original.json').write_bytes(subprocess.check_output(['git','show','4ea17c7:kline_rubric_knowledge.json'],cwd=ROOT))
    cases=sorted((D/'queries').glob('k*.txt'))
    jobs=[(a,f) for f in cases for a in ['old','new']]+[('new',f) for f in sorted((D/'queries').glob('h*.txt'))]
    with ThreadPoolExecutor(8) as pool:list(pool.map(run,jobs))
