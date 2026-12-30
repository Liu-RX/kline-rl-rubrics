"""Preserve accepted observations behind a single actual debit, without repricing."""
from copy import deepcopy
from kline.scoring.reward_schemes import LEVELS


def collect(rows):
    owners={a['group']:a['id'] for a in rows if a['points']>0}
    symptoms={i:[] for i in owners.values()}
    for a in rows:
        if a.get('actual') not in LEVELS or a.get('group') not in owners:
            continue
        sid=a['id']
        entries=symptoms[owners[a['group']]]
        entries.append(dict(source=sid,level=a['actual'],why=a.get('why',''),review=a.get('review',''),
                            ref=deepcopy(a.get('ref',[])),evidence=deepcopy(a.get('generalEvidence',[]))))
        for s in a.get('stateEvidence',[]):
            entries.append(dict(source=sid,stage=s['stage'],level=s['level'],why=s['why'],
                                ref=list(s['frames']),kind=s['kind']))
    return symptoms


def descriptions(d):
    """Match against all verified symptoms. Never expose DROP, advisory or raw proposals."""
    by_owner=d.get('rootSymptoms',{})
    result={}
    for a in d['ledger']:
        if not a['points']:continue
        parts=[a.get('why',''),a.get('review','')]
        for s in by_owner.get(a['id'],[]):
            if s['source']==a['id'] and not s.get('stage'):continue
            parts.extend([s['why'],s.get('review','')])
        result[a['id']]=' '.join(dict.fromkeys(x for x in parts if x))
    return result
