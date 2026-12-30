"""Cold B/C capture and timed replay of archived requests. Never calls a model."""
import os
from contextlib import ExitStack
from unittest.mock import patch
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from time import sleep, monotonic
from kline.scoring.atomic import read, save
from . import supplemental, rescue_code, browser_budget, batch_schedule

def replay(out, stage, browser, models, token, model, effort):
    source = Path(model)
    browser_budget.slots = browser
    pages = read(out/'pages.json')
    folder = source / {'agent':'', 'B':'supplemental/B','C':'supplemental/C',
                       'review':'reviewed'}.get(stage,stage)
    def delay(key):
        for f in (folder/'runs'/key/'calls').glob('*.json'):
            with models:
                sleep(read(f)['seconds']/float(effort))
    def judge(key,*args):
        delay(key)
        return read(folder/key/'verdict.json')

    def job(k):
        def wait_for(path):
            while not path.exists():
                sleep(.025)
        if stage in ('B','C'):
            supplemental.collect(k,pages[k],out/'supplemental',None,stage)
        elif stage == 'impact':
            return  # timings already included in final
        else:
            for dependency in {'visual':['agent'],'final':['visual'],'review':['final','B','C']}.get(stage,[]):
                wait_for(out/dependency/k)
            delay(k)
            if stage == 'review':
                from .roots_probe import judge as adjudicate
                old = read(folder/'results'/(k+'.json'))
                new = adjudicate(source,out/'frozen',pages,k,'frozen')
                for field in ('ledger','score','rewardScores','rootSymptoms'):
                    assert old[field] == new[field], (k, field)
                for arm in 'BC':
                    path = Path('supplemental')/arm/k/'verdict.json'
                    assert read(source/path) == read(out/path)
                save(out/'reviewed/results'/(k+'.json'),new)
        (out/stage).mkdir(exist_ok=True)
        (out/stage/k).touch()
    with ExitStack() as stack:
        if stage in ('B','C'):
            stack.enter_context(patch.object(supplemental.rescue,'judge_b',judge))
            stack.enter_context(patch.object(rescue_code,'judge_c',judge))
        pool = stack.enter_context(ThreadPoolExecutor(12))
        list(pool.map(job,pages))

def main():
    import sys
    from threading import BoundedSemaphore
    source, dest = map(Path,sys.argv[1:3])
    keys = sys.argv[3:]
    assert keys and not dest.exists()
    pages = read(source/'pages.json')
    speed = os.getenv('QC_REPLAY_SPEED','30')
    modes = ('serial','parallel')
    for mode in (modes[::-1] if os.getenv('QC_REVERSE')=='1' else modes):
        out = dest/mode
        save(out/'pages.json',{k:pages[k] for k in keys})
        start = monotonic()
        if mode == 'serial':
            browser = BoundedSemaphore(int(os.getenv('QC_BROWSER_SLOTS',4)))
            models = BoundedSemaphore(int(os.getenv('QC_MODEL_SLOTS',32)))
            for stage in ('agent','visual','final','B','C','review'):
                replay(out,stage,browser,models,None,str(source),speed)
        else:
            batch_schedule.schedule(out,str(source),speed,replay)
        print(mode,round(monotonic()-start,2),len(keys),flush=True)

if __name__ == '__main__':
    main()
