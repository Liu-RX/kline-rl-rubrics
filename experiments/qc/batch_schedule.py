"""Isolate stage globals, share capacity and stream completed pages via atomic files."""
import multiprocessing as mp
from multiprocessing.connection import wait
import os
from time import monotonic
from uuid import uuid4

from kline.scoring.atomic import read

PRODUCERS = {'judging': {'agent'}, 'inspecting': {'visual'},
             'reviewing': {'final', 'B', 'C'}}
STAGES = ('agent', 'impact', 'B', 'C', 'visual', 'final', 'review')


def worker(out, stage, browser, models, token, model, effort):
    from . import eight_run as run, browser_budget, supplemental, trio_prefetch
    os.environ['QC_DEFER_REVIEW'] = '1'
    os.environ['QC_TRIO_LAUNCH'] = token
    browser_budget.slots = browser
    from . import rescue_code
    rescue_code.slots = browser
    run.MODEL, run.api.reasoning_effort = model, effort
    run.OUT = out
    profile = os.getenv('KLINE_JUDGE_PROFILE')
    if profile:
        from kline.models import PROFILES, service
        if PROFILES[profile][:2] != (model,effort):
            raise ValueError('inconsistent judge profile')
        run.setup = lambda: service(profile)
    original = run.api.ask

    def bounded(*args, **kwargs):
        start = monotonic()
        with models:
            acquired = monotonic()
            try:
                for attempt in range(3 if profile else 1):
                    try:
                        return original(*args, **kwargs)
                    except OSError as exc:
                        if not profile or attempt == 2 or getattr(exc,'code',500) in (400,401,403):
                            raise
            finally:
                print('model_time', stage, run.api.worker.key,
                      round(acquired-start, 3), round(monotonic()-acquired, 3), flush=True)

    run.api.ask = bounded
    if stage == 'agent':
        run.agents()
    elif stage == 'impact':
        run.configure()
        trio_prefetch.batch(out)
    elif stage in ('visual', 'final'):
        run.stage(stage)
    elif stage in ('B', 'C'):
        supplemental.batch(out, stage)
    elif stage == 'review':
        supplemental.review_all(out)
    else:
        raise ValueError(stage)


def slots(ctx, name, default):
    count = int(os.getenv(name, default))
    if count < 1:
        raise ValueError(name)
    return ctx.BoundedSemaphore(count)


def schedule(out, model, effort, target=worker):
    ctx = mp.get_context('spawn')
    browser = slots(ctx, 'QC_BROWSER_SLOTS', 4)
    models = slots(ctx, 'QC_MODEL_SLOTS', 32)
    token = uuid4().hex
    running = {}
    begin = monotonic()
    try:
        for marker in PRODUCERS:
            (out/marker).touch()
        for stage in STAGES:
            proc = ctx.Process(target=target, name=stage,
                               args=(out, stage, browser, models, token, model, effort))
            proc.start()
            running[proc.sentinel] = proc
        while running:
            for sentinel in wait(list(running)):
                proc = running.pop(sentinel)
                proc.join()
                print('stage_end', proc.name, proc.exitcode, round(monotonic()-begin, 3), flush=True)
                if proc.exitcode:
                    raise RuntimeError(f'{proc.name} failed ({proc.exitcode}), resume batch')
            active = {p.name for p in running.values()}
            for marker, producers in PRODUCERS.items():
                if active.isdisjoint(producers):
                    (out/marker).unlink(missing_ok=True)
        for key in read(out/'pages.json'):
            read(out/'reviewed/results'/(key+'.json'))['score']
    finally:
        for proc in running.values():
            if proc.is_alive():
                proc.terminate()
            proc.join()
        for marker in PRODUCERS:
            (out/marker).unlink(missing_ok=True)
