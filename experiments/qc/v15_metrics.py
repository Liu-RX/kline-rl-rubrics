"""Offline comparison of cached V15 labels and our diagnostic candidates."""
import json
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / 'evaluation/v2/qc'


def read(path):
    return json.loads(path.read_text())


def stats(rows, field, indices=range(8)):
    pairs = Counter((row['truth'][i], row[field][i]) for row in rows
                    for i in indices if row['truth'][i] in (0, 1))
    tp, fp, fn, tn = [pairs[p] for p in [(0, 0), (1, 0), (0, 1), (1, 1)]]
    def pct(a, b):
        return f'{100*a/b:.1f}' if b else '-'
    return (tp, fp, fn, tn, pct(tp+tn, tp+tn+fp+fn), pct(tp, tp+fp),
            pct(tp, tp+fn), pct(2*tp, 2*tp+fp+fn))


if __name__ == '__main__':
    data = read(ROOT.parent / 'h200-p6/replay.json')
    rows = list(data['rows'].values())
    for row in rows:
        row['vision'] = [int(x < 2) for x in row['raw']]
        row['pass'] = [1]*8
        assert row['15'] == [int(not x) for x in row['sources']]
    print('TP FP FN TN accuracy precision recall F1 (%)')
    for n in (100, 64, 164):
        group = [r for r in rows if n == 164 or r['split'] == n]
        assert len(group) == n
        for key in ('pass', 'vision', '12', '13', '15'):
            print(n, key, *stats(group, key))
        valid = [r for r in group if None not in r['truth']]
        print('exact', sum(r['truth'] == r['15'] for r in valid), len(valid))
        print('review', sum(sum(r['review']) for r in group))
        print('truth,vision,V15', Counter((t,v,p) for r in group for t,v,p in
              zip(r['truth'],r['vision'],r['15']) if v != p and t is not None))
        for i, key in enumerate(data['keys']):
            print(key, *stats(group, '15', [i]), 'raw', *stats(group, 'vision', [i])[:3])
    local = []
    for i, r in enumerate(read(D/'labels.json')[2:], 2):
        findings = read(D/f'v2/gemini-3.8-flash/n{i:02}.json')['findings']
        line = dict(truth=[int('fail' not in r[k]) for k in data['keys']])
        for mode in ['all', 'strict']:
            line[mode] = [int(not any(f['id']==k and (mode=='all' or not f['risk'])
                                      for f in findings)) for k in 'CAOEIRDU']
        local.append(line)
    for mode in ['all','strict']:
        print('local', mode, *stats(local, mode))
    verified = [r for r in rows if r['split'] == 64]
    print('page truth,prediction', Counter((min(r['truth']), min(r['15'])) for r in verified))
    print('above 16k', sum(r['tokens'] > 16000 for r in verified))
    review = read(ROOT.parent / 'h200-p6/review58.json')
    assert {(x['id'], x['dimension']) for x in review} == {
        (a, k) for a, r in data['rows'].items() if r['split'] == 64
        for k, t, p in zip(data['keys'], r['truth'], r['15']) if t == p == 0}
    print('reason review', Counter(x['match'] for x in review))
