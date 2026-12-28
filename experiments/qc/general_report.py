"""Publication from sealed ledgers, separate from scoring and issue matching."""
from .general_run import ROOT,DEST,source,read,save
from .merge_report import row,details,compare,csvout
from .merge_match import digest
from .general import lost_pixels
from pathlib import Path
import json
from PIL import Image

def evidence(k,d):
    folder=source(k)/'final/impact'/k
    out=DEST/'images'
    out.mkdir(exist_ok=True)
    links=[]
    for f in sorted(folder.glob('fallback*.jpg')):
        with Image.open(folder/'start.jpg') as a,Image.open(f) as b:
            if a.size!=b.size:continue
            panel,_=lost_pixels(a.convert('RGB'),b.convert('RGB'))
            if panel:
                img=out/(k+f.stem+'.png')
                panel.save(img)
                links.append(str(img.relative_to(DEST)))
    for f in folder.glob('*peak*.jpg'):
        img=out/(k+f.name)
        img.write_bytes(f.read_bytes())
        links.append(str(img.relative_to(DEST)))
    if any(e.get('code')=='supplemental_overlay' for a in d['ledger'] for e in a.get('generalEvidence',[])):
        for s in ('base-full','hover0-full','hover1-full','hover2-full'):
            f=source(k)/'supplemental/B'/k/(s+'.jpg')
            if f.exists():
                img=out/(k+f.name)
                img.write_bytes(f.read_bytes())
                links.append(str(img.relative_to(DEST)))
    if d.get('panPair',{}).get('level') in ('S0','DROP'):
        for label in ('beforePan','afterPan'):
            f=source(k)/'supplemental/control'/k/(label+'.jpg')
            img=out/(k+f.name)
            img.write_bytes(f.read_bytes())
            links.append(str(img.relative_to(DEST)))
    return links

def report():
    old=read(ROOT/'pages.json')
    hold=read(DEST/'holdout.json')
    assert set(hold)=={k for k,p in old.items() if p['group']!='sealed50'}
    audit=read(DEST/'general_audit.json')
    corrections={(x['key'],x['num']):x for x in read(DEST/'corrections.json')}
    rows=[];scores=[];pages=[]
    for k,p in old.items():
        name=k+'.json'
        first=read(DEST/'all/results'/name)
        d=read(DEST/'paired/results'/name)
        assert digest(d)==read(DEST/'paired/seal'/name)
        paid=details(d)
        for a in paid:
            raw=next(r for r in d['ledger'] if r['id']==a['id'])
            a['confirmed']=min((e['level'] for e in raw['confirmed']),default='')
            a['origin']=a['level']
            a['level']=min(a['level'],a['confirmed'] or a['level'])
            a['evidence']=raw.get('generalEvidence',[])
        assert abs(d['score']-min(d['cap'],max(0,1-sum(a['points'] for a in d['ledger'])/100)))<1e-8
        h=hold.get(k,{})
        matches=h['matches'] if k in hold else read(DEST/'paired/matches'/name)
        assert len(matches)==len(p['issues'])
        issues=[]
        for i,m in zip(p['issues'],matches):
            c=corrections.get((k,i['num']))
            if c:m=c['after']
            prev=i['重跑合入']
            def severity(items,hit):
                return next((a['level'] for a in items if hit and a['id']==hit.split()[0]),'')
            x=dict(key=k,num=i['num'],scope=i['scope'],level=i['level'],issue=i['issue'],before=prev,after=row(d,m),
                   firstPass=row(first,read(DEST/'matches'/name)[i['num']-1]) if d.get('panPair',{}).get('level')=='S0' else row(d,m),oldLevel=severity(p['paid']['重跑合入'],prev),newLevel=severity(paid,m),note=c['why'] if c else '')
            issues.append(x);rows.append(x)
        t=dict(key=k,group=p['group'],title=p['title'],firstPass=round(100*first['score'],3),before=p['scores']['重跑合入'],after=round(100*d['score'],3),
               raw=round(100*d['uncapped'],3),cap=d['cap']*100,oldCap=100*p['caps']['重跑合入'],
               oldErrors=','.join((p['audit'] or {}).get('errors',audit.get(k,{}).get('beforeErrors',[]))),errors=','.join(h.get('errors',audit.get(k,{}).get('afterErrors',[]))),
               badCaps=','.join(h.get('caps',[])))
        scores.append(t)
        pages.append(dict(**t,issues=issues,images=evidence(k,d),old=p['paid']['重跑合入'],paid=paid,
                     product='../v28_merge/'+p['product'],ledger='paired/results/'+name,prev='../v28_merge/'+p['ledger'],
                     blocked=[x for x in d['supplemental']['reviews'] if x.get('guard')],
                     audit=h or audit.get(k,{}),pan=d.get('panPair'),oldAudit=p['audit'],overlay=d['impact'].get('overlayReview')))
    assert len(hold)==12 and len(pages)==62
    dev=[x for x in rows if x['scope']!='留出']
    groups={'严重':[x for x in dev if x['level'] in ('S0','S1')],'明确':[x for x in dev if x['scope']=='明确'],
            '含疑点':[x for x in dev if x['scope']!='补查'],'留出':[x for x in rows if x['scope']=='留出']}
    stats={k:compare(xs,'before','after') for k,xs in groups.items()}
    print(stats)
    for key in ['oldLevel','newLevel']:print(key,sum(x[key] in ('S0','S1') for x in groups['严重']))
    save(DEST/'pages.json',pages);save(DEST/'stats.json',stats)
    csvout(DEST/'scores.csv',scores);csvout(DEST/'issues.csv',rows)
    data=json.dumps(dict(stats=stats,pages=pages),ensure_ascii=False).replace('<',r'\u003c')
    (DEST/'index.html').write_text(Path(__file__).with_name('general_board.html').read_text().replace('__DATA__',data))

if __name__=='__main__':report()
