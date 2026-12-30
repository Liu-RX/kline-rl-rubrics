"""Fresh five-page evaluation. Shared objective results and images, paired checklists."""
import sys,time
from concurrent.futures import ThreadPoolExecutor
from . import eight_run as run
from .crossover import HOME,read,save
from kline.legacy.human_qc import RULES,ORIGINAL_RULES
run.OUT=OUT=HOME/'five'

def compare():
    from . import mandatory
    run.configure()
    def arm(mode):
        rules={'old':ORIGINAL_RULES,'new':RULES}[mode]
        mandatory.RULES=rules
        run.api.home=OUT/mode
        def one(key):
            import shutil
            path=OUT/mode/'results'/f'{key}.json'
            if path.exists():
                assert read(path)['mandatory']['rules']==rules
                return
            while not (OUT/'visual/results'/f'{key}.json').exists():
                if not (OUT/'judging').exists() and not (OUT/'inspecting').exists():
                    raise FileNotFoundError(key)
                time.sleep(3)
            q=read(OUT/'rules'/f'{key}.json')
            items=[dict(id=k,check=v) for k,v in rules.items()]
            save(OUT/mode/'rules'/f'{key}.json',dict(q,reward=dict(q['reward'],human_review=items)))
            src=OUT/'visual/supplement'/key
            shutil.copytree(src,OUT/mode/'supplement'/key,dirs_exist_ok=True)
            run.api.worker.key,run.api.worker.seq=key,0
            d=mandatory.finish(run.api.ask,OUT/mode,key,q['query'],items,q['agentSpec']['objective'],read(OUT/'visual/results'/f'{key}.json'))
            save(path,d)
            print('done',mode,key,d['score'])
        with ThreadPoolExecutor(5) as pool:list(pool.map(one,read(OUT/'pages.json')))

    arm(sys.argv[2])

if __name__=='__main__':
    stage=sys.argv[1]
    if stage=='generate':
        with ThreadPoolExecutor(5) as pool:list(pool.map(run.generate,[(k,p['query']) for k,p in read(OUT/'pages.json').items()]))
    elif stage=='agent':run.agents()
    elif stage=='visual':run.stage(stage)
    elif stage=='compare':compare()
