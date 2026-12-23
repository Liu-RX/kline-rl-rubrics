"""Fixed three-query sample. IDs affect sampling only."""
from concurrent.futures import ThreadPoolExecutor
import json
from .pangu import OUT,DATA,save
from .generate import digest
from .sweep import run

BASE=OUT.parent/'trial3'
SAMPLE=['kline_05','kline_09','kline_extra_K02']


def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def freeze():
    cases=[]
    for r in load(DATA/'index.json'):
        q=r['query_id']
        if q not in SAMPLE:
            continue
        key=r['run_id']
        home=DATA/'tasks'/key/'workspace'
        pages=[n for n in load(home/'delivery.json')['files'] if n.lower().endswith(('.htm','.html'))]
        spec=load(OUT/'rules'/(q+'.json'))
        assert spec['query']==(DATA/'queries'/(q+'.txt')).read_text().strip()
        assert (home/'final_answer.md').exists() and pages
        old=OUT/'checked'/(key+'.json')
        if old.exists():
            assert load(old)['version']==spec['version']
        cases.append(dict(id=key,query_id=q,pages=pages,baseline=old.exists(),parent=spec['version']))
    assert all(sum(r['query_id']==q for r in cases)==5 for q in SAMPLE)
    cases.sort(key=lambda c:c['id'])
    save(BASE/'cases.json',cases)
    print(len(cases),sum(r['baseline'] for r in cases),digest(cases),flush=True)
    return cases


if __name__=='__main__':
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(run,freeze()))
