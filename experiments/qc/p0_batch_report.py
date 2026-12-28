"""Post-score comparison. Labels are only read here, outside scoring."""
import os,json,hashlib
from statistics import mean,median
from collections import Counter
from pathlib import Path
from urllib.parse import quote
from .p0_batch import OUT,HOME,read,save,run
from concurrent.futures import ThreadPoolExecutor
OLD=HOME/'sealed50'
NEW=HOME/'p0fresh100'
PROMPT="""你是独立语义核对员。给出两套实际扣分和人工问题。逐条按具体对象、操作状态、故障和方向匹配到行ID。仅同类、同一页其他问题、可能导致、只提到而未实际扣分都不算。例：悬停遮挡量柱不能用悬停遮挡蜡烛、标签裁切或正常解释匹配。一个扣分可明确覆盖多条。只返回 JSON {"hits":[["人工问题ID","before的扣分行ID或空字符串","after的扣分行ID或空字符串"]]}。不确定留空。"""
def paid(rows):
    return {a['id']:a['review'] for a in rows if a['points']>0}
def align(key,refs,before,after):
    if not refs:return []
    if not before and not after:return [['',''] for _ in refs]
    run.api.worker.key,run.api.worker.seq=key,0
    payload=dict(issues={str(i):x['why'] for i,x in enumerate(refs,1)},before=before,after=after)
    fingerprint=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
    f=OUT/'alignment'/(key+'.json')
    if f.exists() and read(f)['digest']==fingerprint:return read(f)['pairs']
    for i in range(4):
        try:
            answer=run.api.ask(PROMPT,payload)
            m={str(j):[b or '',a or ''] for j,b,a in answer['hits']}
            assert set(m)==set(payload['issues'])
            pairs=[m[j] for j in payload['issues']]
            assert all((not b or b in before) and (not a or a in after) for b,a in pairs)
            save(f,dict(digest=fingerprint,pairs=pairs))
            return pairs
        except Exception:
            if i==3:raise
def load_refs():
    refs=read(OLD/'reference.json')
    for tag in ('extra_refs','finance_refs'):
        f=OLD/(tag+'.json')
        if f.exists():
            for k,v in read(f).items():
                refs[k].extend(dict(a,extra=True) for a in v)
    if (NEW/'reference.json').exists():refs.update(read(NEW/'reference.json'))
    verified=read(NEW/'verification.json')
    for k,v in verified.items():
        for a in refs[k]:
            if a['level'] in ('S0','S1'):
                a['verification']={i:v[i] for i in ('status','reason','confirmed')}
    return refs
def link(path):return quote(os.path.relpath(path,OUT))
def load(k,p,refs,old,gold,correct,audit):
    runtime=OUT/'runtime'
    base=runtime if (runtime/'reviewed/results'/(k+'.json')).exists() else OUT
    file=base/'reviewed/results'/(k+'.json')
    d=read(file)
    assert abs(d['score']-min(d['cap'],max(0,1-sum(a['points'] for a in d['ledger'])/100)))<1e-8
    assert len(d['ledger'])==len(read(OUT/'rules'/(k+'.json'))['reward']['atoms'])+9
    assert hashlib.sha256(Path(p['path']).read_bytes()).hexdigest()==gold[k]['sha']
    before=d['beforeSupplement']
    evidence=d['supplemental']
    pairs=align(k,refs[k],paid(before['ledger']),paid(d['ledger']))
    matches=correct.get(k,{})
    labels=[dict(a,b=b,h=h) for i,(a,pair) in enumerate(zip(refs[k],pairs),1) for b,h in [matches.get(str(i),pair)]]
    for label in labels:
        if label['h']:assert label['h'] in paid(d['ledger'])
        if label['b']:assert label['b'] in paid(before['ledger'])
    shots={}
    for group in ('B','C','control','review'):
        for f in sorted((OUT/'supplemental'/group/k).glob('*.jpg')):
            shots[group+'/'+f.stem]=link(f)
    for f in sorted((base/'final/impact'/k).glob('*.jpg')):shots['专项/'+f.stem]=link(f)
    script=read(OUT/'supplemental/C'/k/'run.json')
    return dict(k=k,audit=audit.get(k,[]),scriptExit=script['result'].get('exit'),errors=[s for s in script['shots'] if s.startswith('error')],old=k in old,q=p['query'],page=link(p['path']),record=link(file),
                original=old[k]['score'] if k in old else None,before=before['score'],score=d['score'],cap=d['cap'],
                raw=d['uncapped'],severity=d['severity'],notes=list(gold[k]['notes'].values()),
                rows=d['ledger'],labels=labels,checks=evidence['accounts'],reviews=evidence['reviews'],
                candidates=evidence['candidates'],shots=shots,script=link(OUT/'supplemental/C'/k/'run.json'))
def summarize(xs):
    labels=[a for x in xs for a in x['labels']]
    valid=[a for a in labels if a['level'] in ('S0','S1','S2') and '疑点' not in a['why'] and a.get('verification',{}).get('confirmed',True)]
    def hits(rows):return [len(rows),sum(bool(a['b']) for a in rows),sum(bool(a['h']) for a in rows)]
    return dict(count=len(xs),raw=hits([a for a in labels if not a.get('extra')]),human=hits([a for a in valid if not a.get('extra')]),serious=hits([a for a in valid if a['level'] in ('S0','S1')]),allValid=hits(valid),
        mean=[round(100*mean(x[k] for x in xs),2) for k in ('before','score')],
        median=round(100*median(x['score'] for x in xs),2),severity=dict(Counter(x['severity'] for x in xs)),
        changed=sum(x['score']<x['before']-1e-8 for x in xs),accounts=sum(bool(x['checks']) for x in xs),
        reviewed=dict(Counter(a['level'] for x in xs for a in x['reviews'])),high=sum(x['score']>=.9 for x in xs))
def main():
    run.OUT=OUT/'posthoc'
    run.configure()
    pages=read(OUT/'pages.json')
    old={a['k']:a for a in read(OLD/'report.json')['pages']}
    gold={**read(OLD/'gold.json'),**read(NEW/'gold.json')}
    refs=load_refs()
    edits=OUT/'corrections.json'
    correct=read(edits) if edits.exists() else {}
    audit={}
    for name in ['charges_a','charges_b','charges_extra']:
        f=OUT/(name+'.json')
        if f.exists():audit.update(read(f))
    jobs=[k for k in pages if k in refs and (OUT/'reviewed/results'/(k+'.json')).exists()]
    with ThreadPoolExecutor(24) as pool:
        data=list(pool.map(lambda k:load(k,pages[k],refs,old,gold,correct,audit),jobs))
    annotations=OUT/'observations.json'
    notes=read(annotations) if annotations.exists() else {}
    for x in data:x['notice']=notes.get(x['k'],'')
    summary={group:summarize(xs) for group,xs in [('旧集',[x for x in data if x['old']]),('新集',[x for x in data if not x['old']]),('合计',data)] if xs}
    print(summary)
    save(OUT/'report.json',dict(summary=summary,pages=data))
    if data:
        body=Path(__file__).with_name('p0_view.html').read_text()
        (OUT/('index.html' if len(data)==150 else 'preview.html')).write_text(body.replace('/*DATA*/',json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')))
if __name__=='__main__':main()
