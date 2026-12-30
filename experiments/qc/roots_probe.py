"""Paired root adjudication with frozen evidence. Live arms use Neon High."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import local
import sys, os, time, random
from kline.scoring.atomic import read, save
from . import general, quality, state_review, delivery, next100
from kline.scoring.formal_reward import reprice


def judge(source, dest, pages, key, arm):
    old = read(source/'reviewed/results'/(key+'.json'))
    d = read(source/'final/results'/(key+'.json'))
    calls = [read(f) for f in sorted((source/'reviewed/runs'/key/'calls').glob('*.json'))]
    answers = [v['answer'] for v in calls]
    api = next100.run.api
    api.worker.key, api.worker.seq = key, 0
    live = delivery.contextual(api.ask, pages[key]) if arm != 'frozen' else None
    def ask(prompt, payload, images):
        if prompt.startswith(general.CLUSTER) or prompt.startswith(quality.PAIR_RULE):
            if arm != 'frozen':
                return live(prompt, payload, images)
            field = 'groups' if prompt.startswith(general.CLUSTER) else 'pairs'
        elif '拖动模式' in prompt:
            field = 'mode'
        elif '同一悬停浮窗' in prompt:
            field = 'ids'
        else:
            raise ValueError('unsupported review')
        return next(v for v in answers if field in v)
    report = old['supplemental']
    d['supplemental'] = report
    extra = [dict(code='supplemental_'+x['kind'],candidate=x['id'],why=x['why'],
                  frames=x['refs'],level=x['level']) for x in report['reviews'] if x['level']!='DROP']
    d = general.charge(d,ask,extra,combine=arm=='combined')
    assert not any(g.get('row') for v in old['visualDelta'].values() for g in v['groups'])
    assert old.get('panPair',{}).get('level') != 'S0'
    d = quality.finalize(d,ask,source/'supplemental',key,pages[key]['path'])
    for stage, report in old['stateReview'].items():
        if report.get('accepted'):
            d = state_review.apply(d,deepcopy(report),stage,report['folder'])
    d = reprice(d)
    def signature(x):
        return [(a['id'],a.get('actual'),a.get('group'),a['points'],a['why']) for a in x['ledger']]
    summary = dict(score=d['score'],original=old['score'],ledger=signature(old)==signature(d),
                   scores=old['rewardScores']==d['rewardScores'],roots=old['rootSymptoms']==d['rootSymptoms'])
    if arm == 'frozen':
        assert all(summary[k] for k in ('ledger','scores','roots'))
    save(dest/'results'/(key+'.json'),dict(summary=summary,ledger=d['ledger'],scores=d['rewardScores']))
    print(arm,key,summary,flush=True)
    return d


class CallFolders(local):
    """full_agent uses one shared output directory. Route concurrent arms separately."""
    def __truediv__(self, part):
        return self.folder/part


def main():
    src, out = map(Path,sys.argv[1:3])
    keys = sys.argv[3:]
    pages = read(src/'pages.json')
    if not keys or len(keys)!=len(set(keys)) or any(
            not k.isalnum() or k not in pages for k in keys):
        raise ValueError('supply unique archive keys')
    out.mkdir(parents=True,exist_ok=False)
    os.environ['QC_COMBINE_ROOTS']='1'
    with ThreadPoolExecutor(12) as pool:
        list(pool.map(lambda k:judge(src,out/'frozen',pages,k,'frozen'),keys))
    next100.configure('B')
    folders = next100.run.api.home = CallFolders()
    def work(job):
        arm,key = job
        folders.folder = out/arm
        start = time.monotonic()
        judge(src,out/arm,pages,key,arm)
        return arm,key,time.monotonic()-start
    jobs = [(arm,k) for k in keys for arm in ('original','combined')]
    random.Random(42).shuffle(jobs)
    with ThreadPoolExecutor(24) as pool:
        save(out/'times.json',list(pool.map(work,jobs)))

if __name__ == '__main__':
    main()
