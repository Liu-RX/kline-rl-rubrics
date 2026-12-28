from .quality_run import OUT,DEST,read,save
from .quality_scores import causes,scores
from .merge_report import csvout
from statistics import mean
from collections import Counter
from pathlib import Path
import json

def metrics(rows,col):
    c=Counter(r[col] for r in rows)
    return dict(unique=len(c),pairs=sum(x*(x-1)//2 for x in c.values()),at80=c[80],at50=c[50],
                mean=round(mean(r[col] for r in rows),2),most=c.most_common(3))

def report():
    pages=read(DEST/'pages.json')
    rows=[];cards=[];issues=[]
    audit={(x['key'],x['num']):x for x in read(OUT/'audit.json')}
    for p in pages:
        k=p['key']
        d=read(OUT/'popup'/(k+'.json'))
        r=dict(key=k,group=p['group'],title=p['title'],previous=p['after'],**scores(d))
        rows.append(r)
        for x in p['issues']:
            prev=x['after'].split()[0] if x['after'] else ''
            m=d.get('merged',{}).get(prev,{})
            c=audit.get((k,x['num']),{})
            new=c.get('id',m.get('target',prev))
            assert not new or new in {i for i,l,w in causes(d)}
            issues.append(dict(key=k,num=x['num'],scope=x['scope'],level=x['level'],issue=x['issue'],before=prev,after=new,reason=c.get('note',m.get('why',''))))
        notes=[a['modeReview']['why'] for a in d['ledger'] if a.get('modeReview',{}).get('drop') and a.get('actual')=='DROP']
        notes.extend(x['why'] for x in d.get('evidenceReview',{}).values() if x['level']!='DROP')
        notes.extend(x['why'] for x in d.get('merged',{}).values())
        cards.append(dict(**r,product=p['product'],notes=notes,causes=causes(d)))
    stats={}
    for col in ['previous','cap','raw','fixed','hybrid']:
        stat=stats[col]={g:metrics([r for r in rows if g=='all' or r['group']==g],col) for g in ['all','sealed50','pass','fail']}
        stat['wins']=sum((a[col]>b[col])+.5*(a[col]==b[col]) for a in rows if a['group']=='pass' for b in rows if b['group']=='fail')
        print(col,stat['all'],stat['pass']['mean'],stat['fail']['mean'],stat['wins'])
    csvout(OUT/'issues.csv',issues)
    csvout(OUT/'scores.csv',rows)
    save(OUT/'stats.json',stats)
    (OUT/'index.html').write_text(Path(__file__).with_name('quality_board.html').read_text().replace('__DATA__',json.dumps(cards,ensure_ascii=False).replace('<',r'\u003c')))
if __name__=='__main__':report()
