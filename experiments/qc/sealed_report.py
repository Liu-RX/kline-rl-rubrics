"""Post-hoc only. Requires a complete frozen score set before joining human labels."""
from pathlib import Path
from urllib.parse import quote
from collections import Counter
from statistics import mean,median
import json,sys
from .sealed50 import OUT,read
from .real50 import save,sha

def rel(p):
    return quote(str(p.relative_to(OUT)))

def optional(name):
    p=OUT/(name+'.json')
    return read(p) if p.exists() else {}

def result(k,p,path):
    d=read(path)
    spec=read(OUT/'rules'/path.name)
    assert spec['query']==p['query']
    assert d['policy']=='atomic-confirmed-v2'
    ledger=d['ledger']
    assert len(ledger)==len(spec['reward']['atoms'])+9
    assert abs(d['score']-min(d['cap'],max(0,1-sum(a['points'] for a in ledger)/100)))<1e-8
    assert len({a['group'] for a in ledger if a['points']})==sum(a['points']>0 for a in ledger)
    assert all(a['level'] in ('S0','S1','S2') for a in ledger if 'parent' in a)
    source=OUT/'visual/browser'/k/'geometry'/k
    evidence=OUT/'final/impact'/k
    shots={f.stem:rel(f) for folder in [source,evidence] for f in sorted(folder.glob('*.jpg'))}
    for a in ledger:
        folder=OUT/'runs'/k if a['id'].startswith('A') else OUT/'visual/supplement'/k
        if a.get('ref') and isinstance(a['ref'][0],int) and 'self' not in a['ref']:
            file=next(folder.glob(f"E{a['ref'][0]}.*"),None)
            if file and file.suffix in {'.png','.jpg'}:a['picture']=rel(file)
        if 'parent' in a:a['original']=spec['office']['rubrics_optimized'][a['parent']-1]['item']
    actions=read(OUT/'runs'/k/'decision.json')['log']
    calculations=[e['result'] for e in actions if e['call'].get('tool')=='calculate']
    return dict(k=k,called=len(calculations),computed=sum('calculation' in r for r in calculations),first=read(OUT/'final/results'/path.name)['score'],query=p['query'],file=rel(Path(p['path'])),record=rel(path),
                shots=shots,ledger=ledger,cap=d['cap'],uncapped=d['uncapped'],
                score=d['score'],severity=d['severity'],confirmed=d['confirmed'],
                diagnostics=d['impact'].get('error'),checks=len(d['financialEvidence']['checks']))

def collect(preview=False):
    pages=read(OUT/'pages.json')
    data=[result(k,p,f) for k,p in pages.items() if (f:=OUT/'revised/results'/(k+'.json')).exists()]
    if preview:return data
    assert len(data)==len(pages)==50
    gold=read(OUT/'gold.json')
    refs=read(OUT/'reference.json')
    matches=optional('alignment')
    extras=[optional(s) for s in ('extra_refs','finance_refs')]
    for x in data:
        k=x['k']
        assert sha((OUT/pages[k]['path']).read_bytes())==gold[k]['sha']
        assert sha(x['query'].encode())==gold[k]['hash']
        x['notes']=list(gold[k]['notes'].values())
        x['refs']=refs[k]
        x['extra']=[a for batch in extras for a in batch.get(k,[])]
        for i,a in enumerate(x['refs']+x['extra'],1):
            a['match']=matches.get(k,{}).get(str(i),'')
            if a['match']:
                row=next(r for r in x['ledger'] if r['id']==a['match'])
                a['specialistRow']=bool(row.get('confirmed'))
                a['levelPaid']=row['actual']
                assert any(r['id']==a['match'] and r.get('actual') in ('S0','S1','S2')
                           and any(z.get('group')==r['group'] and z['points']>0 for z in x['ledger'])
                           for r in x['ledger']),(k,i,a)
    return data

def summary(data):
    rows=[r for x in data for r in x['ledger']]
    scores=[100*x['score'] for x in data]
    refs=[r for x in data for r in x.get('refs',[])]
    def hits(rs):
        return [sum(bool(a.get('match')) for a in rs),len(rs)]
    return dict(n=len(data),mean=mean(scores),median=median(scores),minimum=min(scores),maximum=max(scores),
                first=mean(100*x['first'] for x in data),raw=mean(100*x['uncapped'] for x in data),score90=sum(v>=90 for v in scores),
                full=sum(v>=99.99999 for v in scores),at80=sum(v==80 for v in scores),
                lower=sum(x['uncapped']>x['score'] for x in data),
                caps=Counter(x['cap'] for x in data),severity=Counter(x['severity'] for x in data),
                atoms=Counter(a['level'] for a in rows if 'parent' in a),
                confirmed=Counter(a['code'] for x in data for a in x['confirmed']),
                actual=Counter(a['actual'] for a in rows if a['points']),
                dropped=sum(r.get('actual')=='DROP' for r in rows),
                duplicates=sum(r.get('actual') in ('S0','S1','S2') and not r['points'] for r in rows),
                called=sum(x['called']>0 for x in data),computed=sum(x['computed']>0 for x in data),
                checks=sum(x['checks']>0 for x in data),errors=sum(bool(x['diagnostics']) for x in data),
                allRefs=hits(refs),clear=hits([r for r in refs if '疑点' not in r['why']]),
                major=hits([r for r in refs if r['level']!='S2']),
                extra=hits([r for x in data for r in x.get('extra',[])]))

if __name__=='__main__':
    preview='--preview' in sys.argv
    data=collect(preview)
    stats=summary(data)
    print(json.dumps(stats,ensure_ascii=False))
    if not preview:
        save(OUT/'report.json',dict(stats=stats,pages=data))
        template=Path(__file__).with_name('sealed_view.html').read_text()
        (OUT/'index.html').write_text(template.replace('/*DATA*/',json.dumps([stats,data],ensure_ascii=False).replace('<',r'\u003c')))
