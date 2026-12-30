"""Fixed-query paired evaluation. Labels are accessible only in the report builder."""
from .blind50 import OUT as OLD,HOME,save,read,ThreadPoolExecutor,run
from kline.generation.rubric_atoms import PROMPT,request,compile_atoms
OUT=HOME/'atomic50'
def batch(mode,fn):
    run.configure()
    api=run.api
    api.home=OUT/mode
    def one(k):
        dst=OUT/mode/(k+'.json')
        if dst.exists():return
        api.worker.key,api.worker.seq=k,0
        d=read(OLD/'rules'/(k+'.json'))
        for _ in range(3):
            try:
                value=fn(api.ask,k,d)
                save(dst,value)
                print('done',mode,k,flush=True)
                return
            except Exception as exc:print('retry',k,type(exc).__name__,str(exc)[:60] if isinstance(exc,ValueError) else '',flush=True)
        raise RuntimeError(k)
    with ThreadPoolExecutor(50) as pool:list(pool.map(one,read(OLD/'pages.json')))
def split(ask,k,d):
    return compile_atoms(d['office'],d['reward'],ask(PROMPT,request(d['query'],d['office'])))


def paired(ask,k,d,mode):
    from kline.generation.rubric_atoms import grade
    import time
    f=OUT/'split'/f'{k}.json'
    for _ in range(600):
        if f.exists():break
        time.sleep(1)
    atoms=read(f)
    original=d['office']['rubrics_optimized']
    parents=[]
    for i,x in enumerate(original,1):
        subset=[a for a in atoms if a['parent']==i]
        parents.append(dict(subset[0],item=x['item'],evidence=x['anchors'],level=min(a['level'] for a in subset),share=1,id=f'P{i:02}'))
    criteria=atoms if mode=='atoms' else parents
    folder=OLD/('formal3' if (OLD/'formal3'/k/'result.json').exists() else 'formal2')/k
    impact=read(folder/'result.json')
    fin=impact.get('finance',{})
    log=read(OLD/'runs'/k/'decision.json')['log']
    snippets=[e['result']['text'] for e in log if e['call'].get('tool')=='read' and 'text' in e['result']]
    evidence=dict(extracts='\n'.join(snippets)[:14000],measurements=impact.get('hover',[]),calculations=fin.get('checks',[]),
                  pointer=impact['coverage'].get('impact_states',{}).get('pointer'))
    pics=[]
    for root,names in [(OLD/'instrumented'/k,'initial priceL priceR volL volR zoom panRest wheel2 bottom'),(folder,'stationary refreshed')]:
        for name in names.split():
            p=root/(name+'.jpg')
            if p.exists():pics.append((name,p.read_bytes()))
    return [dict(a,**row) for a,row in zip(criteria,grade(ask,d['query'],criteria,evidence,pics))]

if __name__ == '__main__':
    import argparse
    from functools import partial
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['split','atoms','parent'])
    mode = parser.parse_args().mode
    batch(mode, split if mode=='split' else partial(paired,mode=mode))
