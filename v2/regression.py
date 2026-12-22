"""Revalidate control decisions after gate-only changes. Refuse any changed requirement."""
import json
from .generate import ROOT,save
from .judge import evaluate


def read(p):
    return json.loads(p.read_text())


def replay(root):
    old=read(root/'second/control.json')
    new=read(root/'final/control.json')
    def terms(spec):
        return [dict(i,gate=False) for i in spec['items']]
    if terms(old)!=terms(new) or old['query']!=new['query']:
        raise ValueError('changed criteria require fresh blind judgment')
    for case,expected in [('clean',[]),('wrong',['M1']),('overlay',['V7'])]:
        folder=root/'regression'/case
        result=read(folder/'decision.json')
        if result['version']!=old['version']:
            raise ValueError('wrong original version')
        log=read(folder/'trace.json')['log']
        rows={str(i):[r['score'],r['why'],r['evidence']] for i,r in enumerate(result['rows'],1)}
        seen={r['id'] for r in log if 'image' in r.get('result',{}) and (folder/r['result']['image']).is_file()}
        updated=evaluate(new['items'],rows,log,seen)
        if [r['ref'] for r in updated['rows'] if r['score']!=1]!=expected:
            raise AssertionError(case)
        save(folder/'regated.json',dict(version=new['version'],parent=result['version'],**updated))
        print(case,updated['mean'],updated['failed_gates'])


if __name__=='__main__':
    replay(ROOT/'evaluation/v2/control')
