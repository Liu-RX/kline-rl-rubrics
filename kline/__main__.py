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
        if (d['rewardPolicy'] != policy or not 0 <= score <= 1
                or calculate(d)[0][policy] != score):
            raise ValueError(f'inconsistent reward for {key}')
        if 'supplemental' not in d or d.get('impact',{}).get('error'):
            raise ValueError(f'incomplete assessment for {key}')
        unavailable = [k for k,r in d['stateReview'].items() if r.get('status')=='unavailable']
        rows.append(dict(id=ids[key] if ids else key,reward=score,policy=policy,counts=d['rewardCounts'],
                         gate_failed=d['gateFailed'],unavailable=unavailable,report=str(path)))
    save(dest/'rewards.json',rows)
    return rows


def evaluate(source,profile,policy,cache=None):
    from experiments.qc import eight_run as run, merge_batch
    from experiments.qc.trio_lock import exclusive
    source = source.resolve()
    ids = None
    if source.is_file():
        from .rollouts import prepare
        source,ids = prepare(source,cache or source.parent/'.kline-cache')
    pages,queries = validate(source)
    os.environ.update(KLINE_JUDGE_PROFILE=profile,KLINE_REWARD_POLICY=policy,
                      KLINE_V28='ABC',KLINE_EXTRA_QC='all',KLINE_ROW_QC='all',
                      QC_OUTPUT_LIMIT='65536',QC_DEFER_REVIEW='1')
    os.environ.setdefault('QC_REQUEST_TIMEOUT','1200' if profile=='neon' else '200')
    service(profile)
    run.OUT = source
    run.MODEL,run.api.reasoning_effort = PROFILES['flash'][:2]
    run.setup = lambda: service('flash')
    with exclusive(source/'rules','generate'):
        with ThreadPoolExecutor(int(os.getenv('QC_GENERATE_WORKERS','20'))) as pool:
            list(pool.map(run.generate,queries.items()))
    run.MODEL,run.api.reasoning_effort = PROFILES[profile][:2]
    dest = merge_batch.launch(source,[])
    return rewards(dest,pages,policy,ids)


def main():
    parser = argparse.ArgumentParser(prog='evaluate',description='Generate missing K-line rubrics and emit JSON rewards.')
    parser.add_argument('archive',type=Path,help='rollout JSONL or directory containing pages.json')
    parser.add_argument('--cache',type=Path,help='JSONL snapshot and batch cache directory')
    parser.add_argument('--judge',choices=PROFILES,default='neon')
    parser.add_argument('--policy',choices=list('ABCD'),default='B')
    args = parser.parse_args()
    os.umask(0o077)
    # Redirect at the descriptor level so spawned processes cannot mix logs into JSON.
    with os.fdopen(os.dup(1),'w',encoding='utf-8') as output:
        os.dup2(2,1)
        result = evaluate(args.archive,args.judge,args.policy,args.cache)
        print(json.dumps(result,ensure_ascii=False,allow_nan=False),file=output)


if __name__ == '__main__':
    main()
