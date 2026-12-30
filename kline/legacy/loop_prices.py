"""Cross-check held-out HTML daily arrays against peer workspace market inputs."""
import json, re
from kline.legacy.render_probe import held, DATA, save, BASE
from kline.legacy.p0_market import load_actor, scope, adjustment_anchor
from kline.legacy.regress_check import SYMS

def extract(s):
    arrays = []
    for m in re.finditer('\\[\\s*(?:\\{|\\[|"2026-)', s):
        try:
            a = json.JSONDecoder().raw_decode(s[m.start():])[0]
        except ValueError:
            continue
        if len(a) >= 30 and '2026-' in str(a[:100]):
            arrays.append(a)
    if isinstance(arrays[0][0], str):
        obj = json.JSONDecoder().raw_decode(re.split('application/json"[^>]*>', s)[1])[0]
        arrays = []
        for k, v in obj.get('series', obj).items():
            if not isinstance(v, dict) or 'dates' not in v:
                continue
            fields = dict(d=v['dates'], v=v.get('raw', v)['v'], **{k: v.get('adj', v)[k] for k in 'ohlc'})
            arrays.append([dict(zip(fields, vs)) for vs in zip(*fields.values(), strict=True)])
    return arrays

def normalize(x):
    if isinstance(x, list):
        return dict(zip('dohlcv', x))
    return {k: next((x[h] for h in names if h in x)) for k, names in zip('dohlcv', [('d', 'date'), ('ao', 'o', 'open'), ('ah', 'h', 'high'), ('al', 'l', 'low'), ('ac', 'c', 'close'), ('v', 'vol', 'volume')])}

def audit():
    results = []
    for q in held():
        syms = SYMS[q['id'].split('_')[-1]]
        work = [DATA / 'tasks' / r['run_id'] / 'workspace' for r in q['runs']]
        for j, sym in enumerate(syms):
            actors = [load_actor(w, sym) for w in work]
            for i, (r, w) in enumerate(zip(q['runs'], work)):
                peer = actors[(i + 1) % len(work)]['rows']
                own = actors[i]['rows']
                start, end = scope(q['id'], q['query'], peer)
                base = adjustment_anchor(q['query'], end)
                adj = '前复权' in q['query']
                days = sorted((d for d in peer if start <= d <= end and 'c' in peer[d]))
                arrays = extract((w / r['pages'][0]).read_text('utf8'))
                rows = [normalize(x) for x in (arrays[j] if len(syms) > 1 else arrays[-1])]
                assert [x['d'] for x in rows] == days and days == sorted((d for d in own if start <= d <= end and 'c' in own[d]))
                if adj:
                    assert own[base]['f'] == peer[base]['f']
                bad = []
                errors = []
                for x in rows:
                    d = x['d']
                    a = peer[d]
                    for k in 'ohlcvf' if adj else 'ohlcv':
                        assert own[d][k] == a[k]
                    scale = a['f'] / peer[base]['f'] if adj else 1
                    for k in 'ohlcv':
                        ref = a[k] * (scale if k != 'v' else 1)
                        err = abs(ref - x[k])
                        if k != 'v':
                            errors.append(err)
                        if err > (0.000500001 if k != 'v' else 0):
                            bad.append([d, k, ref, x[k]])
                ma = []
                if isinstance(arrays[-1][0], list) or 'ma5' in arrays[-1][0]:
                    history = sorted((d for d in own if d <= end and 'c' in own[d] and ('f' in own[d])))
                    for x, d in zip(arrays[-1], days, strict=True):
                        stop = history.index(d) + 1
                        for n in (5, 20):
                            assert stop >= n
                            ref = sum((own[h]['c'] * own[h]['f'] / own[base]['f'] for h in history[stop - n:stop])) / n
                            value = x[6 if n == 5 else 7] if isinstance(x, list) else x['ma' + str(n)]
                            ma.append(abs(ref - value))
                            if ma[-1] > 0.000500001:
                                bad.append([d, 'ma' + str(n), ref, value])
                results.append(dict(run=r['run_id'], sym=sym, n=len(days), anchor=base if adj else None, max_error=max(errors), ma_count=len(ma), ma_error=max(ma, default=None), bad=bad))
                print(r['run_id'], sym, len(rows), round(max(errors), 7), len(bad), bad[:1])
    save(BASE.parent / 'loop/price_audit.json', results)
if __name__ == '__main__':
    audit()
