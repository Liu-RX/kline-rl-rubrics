"""Re-run fresh browser checks against locked, pre-integration rubric decisions."""
from .blind50 import OUT,read,save,ThreadPoolExecutor
from .impact import inspect
import sys

def replay(stage,keys):
    pages=read(OUT/'pages.json')
    def one(k):
        p=pages[k]
        root=OUT/stage/k
        result=inspect(p['path'],p['query'],root)
        assert 'error' not in result and not any('error' in v for v in result['coverage'].values() if isinstance(v,dict)),k
        save(root/'result.json',result)
        print(k,[f['code'] for f in result['findings']],result['coverage']['impact_states'].get('nearPointer'),flush=True)
    with ThreadPoolExecutor(7) as pool:list(pool.map(one,keys or pages))
if __name__=='__main__':replay(sys.argv[1],sys.argv[2:])

def score(stage, browser):
    from kline.scoring.formal_reward import adjudicate
    result={}
    for k,p in read(OUT/'pages.json').items():
        before=read(OUT/'final/results'/f'{k}.json')
        src=OUT/browser/k/'result.json'
        if browser=='formal3' and not src.exists():src=OUT/'formal2'/k/'result.json'
        impact=read(src)
        r=adjudicate(before,impact)
        assert r['reversals'] or r['score']<=before['score']+1e-9
        save(OUT/stage/k/'scored.json',r)
        result[k]=dict(before=before['score'],after=r['score'],codes=[a['code'] for a in r['confirmed']])
        if r['confirmed'] or r['advisory']:print(k,round(before['score']*100,2),round(r['score']*100,2),result[k]['codes'],[f['code'] for f in r['advisory']])
    save(OUT/stage/'summary.json',result)
    return result
