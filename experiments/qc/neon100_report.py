"""Show strict issue overlap, audit trails and paired uncertainty on matching pages."""
import json,random,statistics,sys
from collections import Counter
from urllib.parse import quote
from pathlib import Path
from .neon100 import ARMS,PAGES,frames,OUT,D,save,read
from .neon_match import references
from .merge_report import csvout
from .recall_diagnosis import family

def stats(items):
    pairs=Counter((bool(x['flash']),bool(x['neon'])) for x in items)
    both=pairs[True,True]
    f=pairs[True,False]
    n=pairs[False,True]
    return dict(total=len(items),flash=both+f,neon=both+n,both=both,flashOnly=f,neonOnly=n,
                neither=pairs[False,False],union=both+f+n)

def interval(items):
    # Cluster by page so multi-issue pages remain intact.
    by_page={}
    for x in items:
        row=by_page.setdefault(x['key'],[0,0])
        row[0]+=bool(x['neon'])-bool(x['flash'])
        row[1]+=1
    values=list(by_page.values())
    rng=random.Random(1024)
    deltas=[]
    for _ in range(5000):
        a,b=zip(*rng.choices(values,k=len(values)))
        deltas.append(round(100*sum(a)/sum(b),2))
    return [sorted(deltas)[i] for i in (125,4874)]

def report(final=True):
    gold=read(D/'gold.json')
    refs=references()
    independent={}
    for name in ('human_review1','human_review2','serious_review'):
        path=OUT/(name+'.json')
        if path.exists():
            for x in read(path):
                idx=x['key'],str(x['num'])
                assert idx not in independent
                independent[idx]=x
    cards=[];issues=[];cost=[];counts=[]
    for key,p in PAGES.items():
        name=key+'.json'
        if not (OUT/'matches'/name).exists():continue
        docs={a:read(OUT/a/name) for a in ARMS}
        assert docs['flash']['digest']==docs['neon']['digest']
        raw=read(OUT/'matches'/name)
        assert len(raw)==len(refs[key])
        card=dict(key=key,title=p['query'],group=gold[key]['kind'],issues=[],
                  product=quote(str(Path(p['path']).relative_to(OUT.parent))),
                  frames={f.stem:str(f.relative_to(D)) for f in frames(key)})
        for arm,d in docs.items():
            assert (d['model'],d['effort'])==ARMS[arm][:2]
            card[arm]=d['findings']
            u=d['usage']
            cost.append(dict(key=key,group=card['group'],model=arm,seconds=round(d['seconds'],1),
                             attempts=d['attempt'],limit=d['limit'],tokens=u['completion_tokens'],
                             reasoning=(u.get('completion_tokens_details') or {}).get('reasoning_tokens'),
                             candidates=len(d['findings']),risk=sum(x.get('risk') is True for x in d['findings'])))
        for item,pair in zip(refs[key],raw):
            assert str(pair['num'])==item['num']
            idx=key,item['num']
            if final and (item['group']=='明确' or item['confirmed']=='True'):assert idx in independent,idx
            match=independent.get(idx,pair)
            row=dict(key=key,num=item['num'],group=item['group'],issue=item['issue'],
                     family=family(item['issue']) if item['group']!='补查' else '补查',
                     severe=item['confirmed']=='True',paid=item['hit'],review=match.get('why',''))
            for arm in ARMS:
                hit=str(match[arm] or '')
                if hit:assert 1<=int(hit)<=len(docs[arm]['findings']),(idx,hit)
                row[arm]=hit
                row[arm+'Auto']=pair[arm]
                row[arm+'Risk']=bool(hit and docs[arm]['findings'][int(hit)-1].get('risk') is True)
            card['issues'].append(row);issues.append(row)
        cards.append(card)
    if final:assert len(cards)==100
    clear=[x for x in issues if x['group']=='明确']
    serious=[x for x in issues if x['severe']]
    if final:assert len(clear)==162 and len(serious)==38
    result=dict(pages=len(cards))
    for label,items in [('clear',clear),('serious',serious),('humanSerious',[r for r in serious if r['group']=='明确']),
                        ('extraSerious',[r for r in serious if r['group']=='补查']),
                        ('overlay',[r for r in serious if '浮窗' in r['issue'] or '提示框' in r['issue']]),
                        ('miss',[r for r in clear if not r['paid']]),('missS',[r for r in serious if not r['paid']])]:
        result[label]=stats(items)
        if items and label in ('clear','serious'):
            result[label]['delta95']=interval(items)
            result[label]['nonRisk']={a:sum(bool(x[a]) and not x[a+'Risk'] for x in items) for a in ARMS}
    if final:
        strict=read(OUT/'overlay_strict.json')
        assert len(strict)==21
        result['twoPositions']=stats(strict)
        csvout(OUT/'overlay.csv',strict)
    result['groups']={g:stats([x for x in clear if x['family']==g]) for g in sorted({x['family'] for x in clear})}
    for arm in ARMS:
        entries=[x for x in cost if x['model']==arm]
        if not entries:continue
        result[arm]=dict(first=sum(x['attempts']==1 for x in entries),larger=sum(x['limit']>32768 for x in entries),
                         tokens=round(statistics.mean(x['tokens'] for x in entries)),seconds=statistics.median(x['seconds'] for x in entries),
                         total=sum(x['candidates'] for x in entries),risks=sum(x['risk'] for x in entries),
                         controls=sum(x['candidates'] for x in entries if x['group']=='pass'))
    print(json.dumps(result,ensure_ascii=False))
    if not final:return
    save(OUT/'stats.json',result)
    csvout(OUT/'comparison.csv',issues)
    csvout(OUT/'cost.csv',cost)
    template=Path(__file__).with_name('neon100.html').read_text()
    for token,value in [('__CARDS__',cards),('__STATS__',result)]:
        template=template.replace(token,json.dumps(value,ensure_ascii=False).replace('<',r'\u003c'))
    (OUT/'index.html').write_text(template)

if __name__=='__main__':report('--partial' not in sys.argv)
