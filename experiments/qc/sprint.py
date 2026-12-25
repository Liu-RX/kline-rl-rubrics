"""Re-score only the visual block against frozen tool logs; preserve final objective decisions."""
from . import full_agent as runner
from .full_specs import OUT, ROOT, read
from visual_pass import compile_visual, grade
from concurrent.futures import ThreadPoolExecutor
from generate_kline_rubrics_llm import Services
import sys
BASE=OUT/'neon'
DEST=OUT/'sprint'

def run(key):
    mode=sys.argv[1]
    out=DEST/mode/(key+'.json')
    if out.exists():return
    runner.worker.key,runner.worker.seq=key,0
    spec=read(OUT/'rules'/(key+'.json'))
    folder=BASE/'runs'/key
    decision=read(folder/'decision.json')
    result=read(BASE/'results'/(key+'.json'))
    n=len(spec['agentSpec']['objective'])
    original=result['terms'][n:]
    refs=[e for e in decision['log'] if 'image' in e['result']]
    frames=[refs[0]]+[e for e in refs[-4:] if e!=refs[0]]
    rules=compile_visual(spec['query'],original,any(e['result'].get('sliders') for e in refs))
    if mode=='original':rules={str(i):t for i,t in enumerate(original,1)}
    grade(runner.ask,spec['query'],rules,frames,folder,result['rows'][:n],len(original),out)
    print('done',key,flush=True)

if __name__=='__main__':
    runner.model='gemini-4-neon'
    runner.home=DEST/sys.argv[1]
    cfg=dict(x.strip().split('=',1) for x in (ROOT.parent/'gemini_model_config').read_text().splitlines() if x.startswith('model_'))
    runner.client=Services(cfg['model_url'].rstrip('/'),cfg['model_key'],'','')
    with ThreadPoolExecutor(3) as p:list(p.map(run,sys.argv[2:]))
