"""Paired replay of extra evidence on immutable Neon ledgers. Labels select cohorts only."""
import sys
from concurrent.futures import ThreadPoolExecutor
from .next100_rewards import load_rows,D,read,save
from .next100 import configure,run
from .goal_probe import capture

def cohort(stage):
    target={'goals':'未见触发状态','visual':'已取证未识别','roots':'已发现未计分'}[stage]
    return sorted({x['key'] for x in load_rows('misses.csv') if x['stage']==target} |
                  {x['key'] for x in load_rows('scores.csv') if x['group']=='pass'})

def main(stage,mode):
    out=D/'p0'/(stage+'-v2' if stage=='visual' else stage)
    pages=read(D/'pages.json')
    if mode=='judge':
        from .state_review import review,apply
        from .delivery import contextual
        configure('B')
        run.api.home=out
    def work(k):
        folder=out/k
        if mode=='capture':
            if stage=='visual':
                from .risk_frames import select
                select(read(D/'B/reviewed/results'/(k+'.json')),D/'B/supplemental',k,folder)
            elif not (folder/'probe.json').exists():capture(pages[k]['path'],folder)
        elif mode=='judge':
            dest=folder/'verdict.json'
            if dest.is_file():return
            if not (folder/'probe.json').exists():raise FileNotFoundError(k)
            d=read(D/'B/reviewed/results'/(k+'.json'))
            run.api.worker.key,run.api.worker.seq=k,0
            p=pages[k]
            from kline.scoring.root_symptoms import collect
            d['rootSymptoms']=collect(d['ledger'])
            report=review(d,contextual(run.api.ask,p),p['query'],p['path'],folder,stage)
            save(dest,report)
            save(folder/'result.json',apply(d,report,stage,folder))
        print('done',k,flush=True)
    with ThreadPoolExecutor(40 if mode=='judge' else 4) as pool:list(pool.map(work,cohort(stage)))

if __name__=='__main__':main(*sys.argv[1:3])
