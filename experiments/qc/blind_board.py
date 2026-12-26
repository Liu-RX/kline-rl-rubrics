"""Join the independently collected issues to the sealed score and detector outputs."""
from .blind50 import OUT,read,save
from pathlib import Path
from statistics import mean,median
import json,re
from urllib.parse import quote
def build():
    labels=read(Path(__file__).with_name('blind50_refs.json'))
    pages=read(OUT/'pages.json')
    gold=read(OUT/'gold.json')
    assert len(set(v['sha'] for v in gold.values()))==len(set(v['hash'] for v in gold.values()))==len(pages)==50
    data=[]
    for k,p in pages.items():
        d=read(OUT/'final/results'/f'{k}.json')
        raw=read(OUT/'impact'/k/'result.json')
        assert 'error' not in raw and 'error' not in str(raw['coverage'])
        flags=raw['findings']
        n=len(d['objective'])
        w=d['visualWeight']
        rows=[]
        for i,(term,row) in enumerate(zip(d['objectiveTerms']+list(d['rules'].values()),d['objective']+d['rows']),1):
            src=OUT/'runs'/k if i<=n else OUT/'visual/supplement'/k
            img=next(src.glob(f'E{row[2]}.*'),None)
            rows.append(dict(i=i,term=term,value=row[0],why=row[1],loss=(1-row[0])*(1 if i<=n else w/len(d['rows']))*100/(n+w),pic=str(img.relative_to(OUT)) if img and img.suffix in ('.png','.jpg') else ''))
        assert abs(100-sum(a['loss'] for a in rows)-100*d['score'])<1e-5
        issues=[]
        for key,code,level,why,index in labels['targets']:
            if key!=k:continue
            if index:assert rows[index-1]['loss']>0
            issues.append(dict(code=code,level=level,why=why,paid=index,hit=any(a['code']==code for a in flags)))
        for f in flags:
            f['review']=labels['exceptions'].get(k,{}).get(f['code'],'')
            assert f['review'] or any(x['code']==f['code'] for x in issues)
        refs=[]
        for folder,patterns in [('manual',['before','after0','after1']),('pointer',['wheel','wheelAfter']),('impact',['peak','empty','brush','stationary','refreshed','zoom','end0','end1']),('instrumented',['initial','priceL','priceR','volL','volR','zoom','drag','wheel2','bottom'])]:
            for name in patterns:
                file=OUT/folder/k/(name+'.jpg')
                if file.exists():refs.append([folder+'/'+name,str(file.relative_to(OUT))])
        data.append(dict(k=k,q=p['query'],url=quote(str(Path(p['path']).relative_to(OUT))),rows=rows,issues=issues,flags=flags,refs=refs,
            obj=100*mean(a[0] for a in d['objective']),n=n,w=w,vis=d['visual']*100,score=d['score']*100,notes=list(gold[k]['notes'].values()),
            dateRisk=any(a['loss'] and re.search('未来|虚构.*2026|2026.*虚构',a['why']) for a in rows[:n])))
    save(OUT/'board.json',data)
    scores=[x['score'] for x in data]
    print('mean/median/90+/perfect',mean(scores),median(scores),sum(s>=90 for s in scores),scores.count(100))
    for group in (True,False):
        s=[x['score'] for x in data if bool(x['issues'])==group]
        print(group,len(s),mean(s),median(s),sum(v>=90 for v in s))
    items=[i for a in data for i in a['issues']]
    for code in ['all','overlay','brush','stale','layout','math']:
        a=[i for i in items if code=='all' or i['code']==code]
        print(code,len(a),sum(i['hit'] for i in a),sum(bool(i['paid']) for i in a))
    (OUT/'index.html').write_text(Path(__file__).with_name('blind_board.html.in').read_text().replace('DATA_HERE',json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')))
if __name__=='__main__':build()
