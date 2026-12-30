"""One invocation per rollout batch. Stdout is reserved for the reward contract."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys

from .models import PROFILES, service
from .scoring.atomic import read, save
from .scoring.reward_schemes import calculate


def validate(source):
    from experiments.qc.delivery import load
    pages = read(source/'pages.json')
    if not isinstance(pages,dict) or not pages:
        raise ValueError('expected non-empty pages.json')
    queries = {}
    for key,p in pages.items():
        q = p['q']
        if not key.isalnum() or not q.isalnum() or not p['query'].strip():
            raise ValueError('invalid run ID, query ID or question')
        if queries.setdefault(q,p['query']) != p['query']:
            raise ValueError('query ID reused for different questions')
        rules = source/'rules'/(q+'.json')
        if rules.exists() and read(rules)['query'] != p['query']:
            raise ValueError(f'stale rules for {q}')
        load(p)
    return pages,queries


def rewards(dest, pages, policy, ids=None):
    rows = []
    for key in pages:
        path = dest/'reviewed/results'/(key+'.json')
        d = read(path)
        score = d['score']
        values, counts, penalties, gate = calculate(d)
        if (d['rewardPolicy'] != policy or not 0 <= score <= 1
                or values[policy] != score or d['rewardScores'] != values
                or counts != d['rewardCounts'] or penalties != d['fixedPenalties']
                or gate != d['gateFailed']):
            raise ValueError(f'inconsistent reward for {key}')
        if ('supplemental' not in d or 'impact' not in d or d['impact'].get('error')
                or not {'row','goals','visual'} <= d.get('stateReview',{}).keys()
                or not set('ABC') <= d.get('visualDelta',{}).keys()):
            raise ValueError(f'incomplete assessment for {key}')
        unavailable = [k for k,r in d['stateReview'].items() if r.get('status')=='unavailable']
        rows.append(dict(id=ids[key] if ids else key,reward=score,policy=policy,counts=d['rewardCounts'],
                         gate_failed=d['gateFailed'],unavailable=unavailable,
                         errors={k:v['error'] for k,v in d['stateReview'].items() if v.get('error')},
                         report=str(path)))
    from experiments.qc.trio_lock import exclusive
    with exclusive(dest,'export'):
        save(dest/'rewards.json',rows)
    return rows


def compile_rules(run,source,queries,shared=None):
    from experiments.qc.trio_lock import exclusive
    run.OUT = source
    run.MODEL,run.api.reasoning_effort = PROFILES['flash'][:2]
    run.setup = lambda: service('flash')

    def generate(job):
        q,query = job
        if shared is None:
            return run.generate(job)
        target = source/'rules'/(q+'.json')
        frozen = shared/(q+'.json')
        with exclusive(shared,q):
            if frozen.exists():
                cached = read(frozen)
                if cached['query'] != query or (target.exists() and read(target)!=cached):
                    raise ValueError('inconsistent frozen rubric')
                if not target.exists():
                    save(target,cached)
            run.generate(job)
            if not frozen.exists():
                save(frozen,read(target))

    with exclusive(source/'rules','generate'):
        with ThreadPoolExecutor(int(os.getenv('QC_GENERATE_WORKERS','20'))) as pool:
            list(pool.map(generate,queries.items()))


def retry_failed_reviews(dest, pages):
    """Keep a copy of failed opinions. Never invalidate unsampled chart probes."""
    from experiments.qc.trio_lock import exclusive
    from uuid import uuid4
    with exclusive(dest,'launch'):
        failed = []
        for key in pages:
            path = dest/'reviewed/results'/(key+'.json')
            if path.exists() and any(v.get('error') for v in read(path)['stateReview'].values()):
                failed.append(path)
        if failed:
            backup = dest/'reviewed/retries'/uuid4().hex
            backup.mkdir(parents=True)
            with exclusive(dest,'export'):
                for path in [*failed,dest/'rewards.json']:
                    if path.exists():
                        path.rename(backup/path.name)
        return len(failed)


def evaluate(source,profile,policy,cache=None,retry_errors=False):
    from experiments.qc.trio_lock import exclusive
    source = source.resolve(strict=True)
    shared = None
    ids = None
    if source.is_file():
        from .rollouts import prepare, generation_version
        source,ids = prepare(source,cache or source.parent/'.kline-cache')
        shared = source.parent/'frozen'/generation_version()
    if not (source/'pages.json').is_file():
        raise ValueError('missing pages.json')
    # Hold this through export. A concurrent repair must not move reports while
    # the first caller is still reading the completed batch.
    with exclusive(source,'evaluate'):
        return run_archive(source,profile,policy,ids,shared,retry_errors)


def run_archive(source,profile,policy,ids,shared,retry_errors):
    from experiments.qc import eight_run as run, merge_batch
    from .preflight import check
    from experiments.qc.delivery import load
    pages,queries = validate(source)
    os.environ.update(KLINE_JUDGE_PROFILE=profile,KLINE_REWARD_POLICY=policy,
                      KLINE_V28='ABC',KLINE_EXTRA_QC='all',KLINE_ROW_QC='all',
                      QC_OUTPUT_LIMIT='65536',QC_DEFER_REVIEW='1')
    os.environ.setdefault('QC_REQUEST_TIMEOUT','1200' if profile=='neon' else '200')
    run.MODEL,run.api.reasoning_effort = PROFILES[profile][:2]
    if all((source/'rules'/(q+'.json')).exists() for q in queries):
        jobs = {k:dict(p,fingerprint=load(p).digest) for k,p in pages.items()}
        dest = source/'batches'/merge_batch.identity(source,jobs)
        if all((dest/'reviewed/results'/(k+'.json')).exists() for k in pages):
            if not retry_errors or not any(
                    v.get('error') for k in pages
                    for v in read(dest/'reviewed/results'/(k+'.json'))['stateReview'].values()):
                return rewards(dest,pages,policy,ids)
    check(pages)
    service(profile)
    compile_rules(run,source,queries,shared)
    run.MODEL,run.api.reasoning_effort = PROFILES[profile][:2]
    if retry_errors:
        jobs = {k:dict(p,fingerprint=load(p).digest) for k,p in pages.items()}
        retry_failed_reviews(source/'batches'/merge_batch.identity(source,jobs),pages)
    dest = merge_batch.launch(source,[])
    return rewards(dest,pages,policy,ids)


def main():
    parser = argparse.ArgumentParser(prog='evaluate',description='Generate missing K-line rubrics and emit JSON rewards.')
    parser.add_argument('archive',type=Path,help='rollout JSONL or directory containing pages.json')
    parser.add_argument('--cache',type=Path,help='JSONL snapshot and batch cache directory')
    parser.add_argument('--retry-errors',action='store_true',help='redo final reviews with tool or model exceptions')
    parser.add_argument('--judge',choices=PROFILES,default='neon')
    parser.add_argument('--policy',choices=list('ABCD'),default='B')
    args = parser.parse_args()
    os.umask(0o077)
    # Redirect at the descriptor level so spawned processes cannot mix logs into JSON.
    with os.fdopen(os.dup(1),'w',encoding='utf-8') as output:
        os.dup2(2,1)
        result = evaluate(args.archive,args.judge,args.policy,args.cache,args.retry_errors)
        print(json.dumps(result,ensure_ascii=False,allow_nan=False),file=output)


if __name__ == '__main__':
    main()
