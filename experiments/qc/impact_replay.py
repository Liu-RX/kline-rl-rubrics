"""Replay archived webpages in new browsers. No archived verdicts passed to inspect."""
from concurrent.futures import ThreadPoolExecutor
from experiments.qc.abc.run import BASE, OUT, HOME, read, save
from experiments.qc.impact import inspect

DEST=HOME/'impact01'
EXTRA=['09853e155c','0f62eee69b','29892a121c']


def inputs():
    extra={**read(HOME/'eight/pages.json'),**read(HOME/'five/pages.json')}
    return {**read(BASE/'pages.json'),**read(OUT/'pages.json'),
            **read(HOME/'impact_holdout/pages.json'),**{k:extra[k] for k in EXTRA}}


def check(item):
    k,p=item
    result=inspect(p['path'],p['query'],DEST/k)
    save(DEST/k/'r.json',result)
    print(k,result.get('error',''),result['coverage'].get('pan'),result['findings'],flush=True)


if __name__=='__main__':
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(check,inputs().items()))
