"""Reward policies over the adjudicated ledger. No model calls or labels."""
import os
from collections import Counter

LEVELS = ('S0','S1','S2')
FIXED = dict(S0=20,S1=10,S2=1)
POLICIES = ('A','B','C','D')


def selected_policy(policy=None):
    value = os.environ.get('KLINE_REWARD_POLICY','B') if policy is None else policy
    if value not in POLICIES:
        raise ValueError('KLINE_REWARD_POLICY must be A, B, C or D')
    return value


def causes(d):
    """Use the worst adjudicated severity in each group, even on a zero-point duplicate."""
    roots = {}
    for a in d['ledger']:
        if a.get('actual') not in LEVELS:
            continue
        group = a['group']
        roots[group] = min(roots.get(group,'S2'), a['actual'],
                           *(e['level'] for e in a.get('confirmed',[])))
    return [(a['id'],roots[a['group']],a.get('why',''))
            for a in d['ledger'] if a['points']>0]


def calculate(d):
    """Return normalized scores, unique root counts and B penalties in points."""
    charged = causes(d)
    counts = Counter(s for _,s,_ in charged)
    gate = any(a.get('gate') and a.get('actual') in LEVELS for a in d['ledger'])
    penalties = {i:FIXED[s] for i,s,_ in charged}
    raw = d['uncapped']
    values = dict(A=min(raw,d['cap'] if 'cap' in d else d['score']),
                  B=max(0,100-sum(penalties.values()))/100,
                  C=raw,
                  D=max(0,raw*100-20*counts['S0']-5*counts['S1'])/100)
    if gate:
        values = dict.fromkeys(POLICIES,0.0)
    return values, {s:counts[s] for s in LEVELS}, penalties, gate


def apply_policy(d,policy=None):
    policy = selected_policy(policy)
    values,counts,penalties,gate = calculate(d)
    d.update(rewardPolicy=policy,rewardScores=values,rewardCounts=counts,
             fixedPenalties=penalties,gateFailed=gate,score=values[policy])
    return d


def main():
    """Reprice cached atomic ledgers without overwriting frozen model outputs."""
    import argparse
    import json
    from pathlib import Path
    from kline.scoring.formal_reward import reprice

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('source',type=Path,help='one result JSON or results directory')
    parser.add_argument('destination',type=Path,help='new directory for repriced copies')
    parser.add_argument('--reward-policy',choices=POLICIES)
    args = parser.parse_args()
    policy = selected_policy(args.reward_policy)
    paths = sorted(args.source.glob('*.json')) if args.source.is_dir() else [args.source]
    if not paths:
        parser.error('empty source')
    args.destination.mkdir(parents=True,exist_ok=False)
    for path in paths:
        result = reprice(json.loads(path.read_text(encoding='utf-8')),policy=policy)
        (args.destination/path.name).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(len(paths),'results with policy',policy)


if __name__=='__main__':
    main()
