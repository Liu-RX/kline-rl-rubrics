"""Read frozen paid ledgers only, without calling a judge."""
from .merge_run import HOME,ROOT,OUT,read,save,Path,os
from .visual_delta import digest
from .delivery import load
from statistics import mean
from urllib.parse import quote
import csv,json


def link(path):
    return quote(os.path.relpath(path,ROOT))
def delta(d):
    return [dict(stage=s,**c,image=link(Path(v['folder'])/('E%d.jpg'%c['ref'])))
            for s,v in d.get('visualDelta',{}).items() for c in v['checks']]
def details(d):
    return [dict(id=a['id'],root=a['group'],amount=round(a['points'],4),level=a['actual'],why=a['why'],review=a['review'],item=a['item']) for a in d['ledger'] if a['points']>0]
def row(d,key):
    if not key:return ''
    a=next(x for x in details(d) if x['id']==key)
    return f"{key} · 组{a['root']} · 行扣{a['amount']:.3f}"
def compare(xs,b,a):
    return dict(total=len(xs),before=sum(bool(t[b]) for t in xs),after=sum(bool(t[a]) for t in xs),
        added=sum(not t[b] and bool(t[a]) for t in xs),lost=sum(bool(t[b]) and not t[a] for t in xs),
        kept=sum(bool(t[b]) and bool(t[a]) for t in xs),
        pages=len(set(t['key'] for t in xs)),pagesBefore=len(set(t['key'] for t in xs if t[b])),
        pagesAfter=len(set(t['key'] for t in xs if t[a])))
def csvout(name,rows):
    with (ROOT/name).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,list(rows[0]));writer.writeheader();writer.writerows(rows)
def report():
    split=read(ROOT/'split.json')
    p0=HOME/'p0_150'
    manifest=read(p0/'official.json')
    refs={p['k']:p['labels'] for p in read(p0/'report.json')['pages']}
    baseline={(a['key'],a['issue']):a['p0_checked'] for a in read(ROOT/'baseline_audit.json')['rows']}
    mods=read(ROOT/'paired_audit.json')
    fix={(a['key'],a['issue']):a for a in read(ROOT/'fresh_corrections.json')}
    hold=read(ROOT/'holdout_audit.json')
    clean=ROOT/'clean'
    changed=read(clean/'pages.json')
    hold.update(read(clean/'holdout_audit.json'))
    fix={k:v for k,v in fix.items() if k[0] not in changed}
    fix.update({(a['key'],a['issue']):a for a in read(clean/'fresh_corrections.json')})
    pages=[];rows=[];proof=[];cost={};diffs=[];decisions=[]
    for k,p in read(OUT/'pages.json').items():
        case=k+'.json'
        g=next(n for n,v in split.items() if k in v)
        p=changed.get(k,p)
        workspace=load(p)
        src=clean if k in changed else OUT
        alignment=(clean if k in changed else ROOT)/'independent'
        path=(clean/'regenerated/results' if k in changed else ROOT/'sealed/full')/case
        before=read(src/'reviewed/results'/case)
        fresh=read(path)
        logs=read(src/'runs'/k/'decision.json')['log']
        assert any(a['result'].get('actor_final')==workspace.answer and a['result'].get('workspace')==workspace.index for a in logs)
        save(ROOT/'deliveries'/case,workspace.context())
        assert fresh['cap']==before['cap'] and fresh['confirmed']==before['confirmed']
        if k not in changed:assert digest(fresh)==read(ROOT/'sealed/full.json')[k]
        if k in changed:assert read(alignment/'seal'/case)==dict(before=digest(before),after=digest(fresh))
        issues=[]
        sets={'重跑对照':before,'重跑合入':fresh}
        if g=='sealed50':
            old=read(p0/manifest[k]['result'])
            full=read(ROOT/'sealed/paired'/case)
            sets={'P0':old,'A':read(ROOT/'paired/A/results'/case),'AB':read(ROOT/'paired/AB/results'/case),'ABC':full,**sets}
            assert old['cap']==full['cap'] and old['confirmed']==full['confirmed']
            assert digest(full)==read(ROOT/'sealed/paired.json')[k]
            assert read(alignment/'seal'/case)==dict(before=digest(before),after=digest(fresh))
            pairs=read(alignment/'matches'/case)
            for i,(l,(b,a)) in enumerate(zip(refs[k],pairs),1):
                correction=fix.get((k,i))
                if correction:b,a=correction['before'],correction['after']
                current=baseline.get((k,i),l['h'])
                hits={'P0':current}
                for s in ['A','AB','ABC']:
                    for m in mods:
                        if m['key']==k and m['stage']==s[-1] and i in m['match'] and m['quality']=='confirmed':
                            current=current or m['row']
                    hits[s]=current
                hits.update(重跑对照=b,重跑合入=a)
                issues.append(dict(key=k,num=i,level=l['level'],scope='补查' if l.get('extra') else ('明确' if (k,i) in baseline else '疑点'),
                    issue=l['why'],original=l['h'],**{s:row(sets[s],v) for s,v in hits.items()},note=correction['why'] if correction else ''))
        else:
            for i,m in enumerate(hold[k]['matches'],1):
                issues.append(dict(key=k,num=i,level='',scope='留出',issue=m['issue'],original='',P0='',A='',AB='',ABC='',
                                   重跑对照=row(before,m['before']),重跑合入=row(fresh,m['after']),note=m['why']))
        rows.extend(issues)
        for x in issues:
            for left,right in ([('P0','ABC'),('P0','重跑合入')] if g=='sealed50' else [])+[('重跑对照','重跑合入')]:
                if bool(x[left])==bool(x[right]):continue
                where=right if x[right] else left
                ref=x[where].split()[0]
                loss=next(a for a in details(sets[where]) if a['id']==ref)
                diffs.append(dict(key=k,num=x['num'],scope=x['scope'],level=x['level'],issue=x['issue'],
                    base=left,variant=right,change='新增' if where==right else '退化',charged=x[where],
                    why=loss['why'],review=loss['review'],scoreBefore=sets[left]['score']*100,scoreAfter=sets[right]['score']*100))
        for arm,d in sets.items():
            for a in details(d):decisions.append(dict(key=k,arm=arm,**a,raw=d['uncapped']*100,score=d['score']*100))
        scores={s:round(d['score']*100,4) for s,d in sets.items()}
        raw={s:round(d['uncapped']*100,4) for s,d in sets.items()}
        reviews={}
        for s in ['ABC','重跑合入']:
            if s not in sets:continue
            reviews[s]=delta(sets[s])
            for c in reviews[s]:
                z=c.get('review',{})
                if z.get('row') and not any(a['id']==z['row'] and a['points'] for a in sets[s]['ledger']):
                    z['rejected']='同组其他行实扣，不计新增'
                    z.pop('row')
            for c in reviews[s]:
                z=c.get('review',{})
                proof.append(dict(key=k,arm=s,stage=c['stage'],ref=c['ref'],action=json.dumps(c['action'],ensure_ascii=False),
                    image=c['image'],hint=json.dumps(c['hint'],ensure_ascii=False),initial=c['value'],reason=c['why'],review=z.get('value',''),
                    verdict=z.get('why',''),guard=z.get('rejected',''),paid=row(sets[s],z['row']) if z.get('row') in {a['id'] for a in details(sets[s])} else ('同组其他行扣分，不计新增' if z.get('row') else '')))
        shots=ROOT/'A'/k if g=='sealed50' else Path(fresh['v28Spec']['path'])/'A'
        pages.append(dict(key=k,group=g,title=p['query'],issues=issues,scores=scores,raw=raw,
            caps={s:d['cap'] for s,d in sets.items()},paid={s:details(d) for s,d in sets.items()},reviews=reviews,
            product=link(p['path']),rules=link(OUT/'rules'/case),delivery=link(ROOT/'deliveries'/case),ledger=link(path),partial=workspace.incomplete,
            old=link(p0/manifest[k]['result']) if g=='sealed50' else '',before=link(src/'reviewed/results'/case),
            visual=link(src/'visual/browser'/k/'geometry'/k/'initial.jpg'),ranges=[link(f) for f in sorted(shots.glob('*.jpg'))],
            audit=hold.get(k,{}),atoms=read(OUT/'rules'/case)['reward']['atoms']))
    assert len([r for r in rows if r['scope']!='留出'])==107
    summary={}
    for key,subset in [('明确',[r for r in rows if r['scope']=='明确']),('原备注',[r for r in rows if r['scope'] in ('明确','疑点')]),
                       ('严重',[r for r in rows if r['level'] in ('S0','S1')]),('留出',[r for r in rows if r['scope']=='留出'])]:
        summary[key]={s:compare(subset,b,s) for b,s in [('P0','A'),('P0','AB'),('P0','ABC'),('重跑对照','重跑合入'),('P0','重跑对照')] if key!='留出' or s=='重跑合入'}
        if key!='留出':summary[key]['跨轮']=compare(subset,'P0','重跑合入')
    for arm,base in [('ABC','P0'),('重跑合入','重跑对照')]:
        xs=[p for p in pages if arm in p['reviews']]
        for s in 'ABC':
            root=ROOT/('paired' if arm=='ABC' else 'regenerated')
            if arm=='ABC':root=root/('ABC'[:'ABC'.index(s)+1])
            ts=[x for p in xs for x in p['reviews'][arm] if x['stage']==s]
            raw_reports=[]
            for p in xs:
                src=(ROOT/'sealed/paired' if arm=='ABC' else
                     clean/'regenerated/results' if p['key'] in changed else ROOT/'sealed/full')
                raw_reports.append(read(src/(p['key']+'.json'))['visualDelta'][s])
            cost[arm+s]=dict(retries=sum(v.get('retries',0) for v in raw_reports),
                modelSeconds=round(sum(v.get('seconds',0) for v in raw_reports)),
                pages=sum(any(x['stage']==s for x in p['reviews'][arm]) for p in xs),images=len(ts),
                flagged=sum(c['value']<1 for c in ts),accepted=sum(c.get('review',{}).get('value',1)<1 for c in ts),
                charged=sum(bool(c.get('review',{}).get('row')) for c in ts))
        cc=[read(f) for f in root.parent.glob('*/runs/*/calls/*.json')] if arm=='ABC' else [read(f) for p in xs for f in ((clean/'regenerated' if p['key'] in changed else root)/'runs'/p['key']/'calls').glob('*.json')]
        cost[arm]=dict(calls=len(cc),tokens=sum((c.get('usage') or {}).get('total_tokens',0) for c in cc),seconds=round(sum(c['seconds'] for c in cc)),
            raw=sum(p['raw'][base]!=p['raw'][arm] for p in xs),changed=sum(p['scores'][base]!=p['scores'][arm] for p in xs),
            means={s:round(mean(p['scores'][s] for p in xs),2) for s in (base,arm)})
    controls=[p for p in pages if p['group']=='pass']
    assert len(controls)==6 and len([r for r in rows if r['scope']=='留出'])==12
    cost['normal']=dict(chargedPages=sum(bool(p['paid']['重跑合入']) for p in controls),
        cappedPages=sum(p['caps']['重跑合入']<1 for p in controls),
        questionablePages=sum(bool(p['audit']['errors']) for p in controls),
        badCapPages=sum(bool(p['audit']['caps']) for p in controls),
        deltaPages=sum(p['paid']['重跑合入']!=p['paid']['重跑对照'] for p in controls))
    save(ROOT/'release.json',{p['key']:dict(ledger=p['ledger'],scores=p['scores'],group=p['group']) for p in pages})
    csvout('changes.csv',diffs)
    csvout('deductions.csv',decisions)
    csvout('issues.csv',rows);csvout('evidence.csv',proof)
    save(ROOT/'summary.json',dict(summary=summary,cost=cost))
    save(ROOT/'pages.json',{p['key']:p for p in pages})
    raw=json.dumps(pages,ensure_ascii=False).replace('<','\\u003c')
    template=Path(__file__).with_name('merge_board.html').read_text()
    (ROOT/'index.html').write_text(template.replace('__SUMMARY__',json.dumps(summary,ensure_ascii=False)).replace('__DATA__',raw))
    print(json.dumps(summary,ensure_ascii=False));print(cost)
if __name__=='__main__':report()
