"""Re-score only the visual block against frozen tool logs; preserve final objective decisions."""
from . import full_agent as runner
from .full_specs import OUT, ROOT, read
from kline.scoring.visual_pass import compile_visual, grade, complete, focus
from concurrent.futures import ThreadPoolExecutor
from kline.generation.generate_kline_rubrics_llm import Services
import argparse
from functools import partial
BASE=OUT/'neon'
DEST=OUT/'sprint'

def run(key, mode='coverage'):
    out=DEST/mode/(key+'.json')
    if out.exists():return
    additional=[]
    if mode=='extended':
        from .extended import extra
        additional=extra(runner.jobs[key][0]/'geometry'/key)
        if not additional:
            from shutil import copytree,copyfile
            copytree(DEST/'probes'/key,out.parent/key,dirs_exist_ok=True)
            copyfile(DEST/'probes'/out.name,out)
            print('unchanged',key,flush=True)
            return
    runner.worker.key,runner.worker.seq=key,0
    spec=read(OUT/'rules'/(key+'.json'))
    if mode=='supplement':
        from .extended import supplement
        supplement(runner.ask,spec['query'],DEST/'probes',key,runner.jobs[key][0]/'geometry'/key,out)
        return
    folder=BASE/'runs'/key
    decision=read(folder/'decision.json')
    result=read(BASE/'results'/(key+'.json'))
    n=len(spec['agentSpec']['objective'])
    original=result['terms'][n:]
    if not original:
        raise ValueError('No visual criteria for '+key)
    refs=[e for e in decision['log'] if 'image' in e['result'] and 'error' not in e['result']]
    frames=[refs[0]]+[e for e in refs[-4:] if e!=refs[0]]
    rules=compile_visual(spec['query'],original,any(e['result'].get('sliders') for e in refs))
    if mode=='original':rules={str(i):t for i,t in enumerate(original,1)}
    if mode in ('coverage','focus','compact','geometry','probes','extended'):
        h=runner.Live(dict(run_id=key),DEST/mode/key)
        h.log=decision['log'].copy()
        try:
            frames=complete(h,rules,frames,folder)
            folder=h.folder
        finally:h.close()
    if mode=='compact':
        rules={str(i):t for i,t in enumerate(original,1)}
    if mode in ('focus','compact','geometry','probes','extended'):
        rules,frames=focus(rules,frames,decision['log'])
    if mode in ('geometry','probes','extended'):
        from .geometry import attach, adjudicate
        rules,frames=attach(runner.jobs[key][0]/'geometry'/key,folder,frames,rules,filtered=mode in ('probes','extended'),additional=additional)
    judge=adjudicate if mode in ('probes','extended') else grade
    judge(runner.ask,spec['query'],rules,frames,folder,result['rows'][:n],len(original),out)
    print('done',key,flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['original','split','coverage','focus','compact','geometry','probes','extended','supplement'])
    parser.add_argument('keys',nargs='+',choices=list(runner.jobs))
    parser.add_argument('--flash',action='store_true',help='Use Flash for visual replay only')
    args=parser.parse_args()
    if args.flash:DEST=OUT/'sprint-flash'
    runner.model='gemini-3.8-flash' if args.flash else 'gemini-4-neon'
    runner.home=DEST/args.mode
    cfg=dict(x.strip().split('=',1) for x in (ROOT.parent/('model_config' if args.flash else 'gemini_model_config')).read_text().splitlines() if x.startswith('model_'))
    runner.client=Services(cfg['model_url'].rstrip('/'),cfg['model_key'],'','')
    runner.archive.D=BASE
    if args.mode in ('coverage','focus','compact','geometry','probes','extended'):runner.ui.submit(runner.start).result()
    try:
        with ThreadPoolExecutor(3) as p:list(p.map(partial(run,mode=args.mode),dict.fromkeys(args.keys)))
    finally:
        if args.mode in ('coverage','focus','compact','geometry','probes','extended'):runner.ui.submit(runner.stop).result()
