"""Keep immutable first scores and blind annotations separate from regression."""
from regress_judge import *
from statistics import mean

def build():
    first=json.loads((BASE/'dashboard/data.js').read_text('utf8').split('=',1)[1].strip().rstrip(';'))
    result=[]
    for x in first:
        t=x['id']
        f=t+'.json'
        qid=t.split('__')[0]
        spec=read(OUT/'rules'/(qid+'.json'))
        new=spec['objective']
        before=x['rows'][:-2]
        assert len(new)==len(before)+2
        rows=before.copy()+[None,None]
        evidence=read(OUT/'evidence'/f)
        verdict=read(OUT/'verdict'/f)['rows']
        claims=read(OUT/'claims'/f)
        if claims['required']:
            verdict.update(read(OUT/'corrections'/f)['rows'])
        for k,v in verdict.items(): rows[int(k)-1]=v
        facts={**evidence['failures'],**claims['failures']}
        for key in facts:
            if rows[int(key)-1][0]!=0:raise ValueError((t,key,'unresolved contradiction'))
        assert all(v and v[0] in (0,1) for v in rows)
        changed=[dict(rule=i+1,old=before[i][0] if i<len(before) else None,new=v[0],reason=v[1])
                 for i,v in enumerate(rows) if (i>=len(before) and not v[0]) or (i<len(before) and v[0]!=before[i][0])]
        rows+=x['rows'][-2:]
        checks=read(OUT/'geometry'/f)
        plots={key:g['geometry'] for key,g in checks.items()}
        record=dict(id=t,before=x['score'],score=mean(s for s,_ in rows),rows=rows,rules=new+spec['subjective'],
                    changes=changed,reviewed=list(verdict),facts=facts,notes=evidence['notes'],series=evidence['series'])
        save(OUT/'published'/f,record)
        result.append({**x,**record,'plots':plots})
    summary=dict(n=len(result),mean=mean(r['score'] for r in result),perfect=sum(r['score']==1 for r in result),
                 objective=sum(len(r['rows'])-2 for r in result),reviewed=sum(len(r['reviewed']) for r in result),
                 failed=sum(v==0 for r in result for v,_ in r['rows'][:-2]),
                 volume=sum(v['volumeBars'] for r in result for v in r['series'].values()),
                 geometry=sum(v['matched'] for r in result for v in r['series'].values()))
    save(OUT/'summary.json',summary)
    print(summary)
    page=OUT/'dashboard'
    page.mkdir(exist_ok=True)
    template=(BASE/'dashboard/index.html').read_text('utf8').replace('逐根验证与 Holdout 盲评对照','已知样本回归 · 首评与新版对照').replace('src=app.js','src=../../render/dashboard/app.js')
    (page/'index.html').write_text(template,'utf8')
    (page/'data.js').write_text('const data='+json.dumps(result,ensure_ascii=False,allow_nan=False)+';','utf8')

if __name__=='__main__':build()
