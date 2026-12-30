"""Keep immutable first scores and blind annotations separate from regression."""
from kline.legacy.regress_judge import *
from statistics import mean
from urllib.parse import unquote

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
    template=(BASE.parent/'p0/dashboard/index.html').read_text('utf8').replace('Workspace 行情','留出集').replace('脚本质检','逐根质检')
    template=template.replace('<script defer src="../../atomic','<script defer src="app.js"></script>\n  <script defer src="../../atomic')
    groups={}
    for r in result:
        tid=r['id']
        key=tid.split('__')[0]
        ticker=' / '.join(sorted({x.split()[0] for x in r['series']}))
        group=groups.setdefault(key,dict(id=key,title=r['title'],query=r['task'],ticker=ticker,
                              group='held',rules=read(OUT/'rules'/(key+'.json')),runs=[]))
        shots={}
        for suffix,label in [('', 'D'),('initial','首次悬停'),('zoom','缩放'),('pan','平移'),('周线','周线'),('BAC','切换 BAC')]:
            image=BASE/'shots'/(tid+suffix+'.png')
            if image.exists():shots[label]='../../render/shots/'+image.name
        if (OUT/'shots'/(tid+'.png')).exists():shots['周线连续缩放']='../shots/'+tid+'.png'
        group['runs'].append(dict(r,run_id=tid,pages=[unquote(r['link'].split('/')[-1])],links=[r['link']],
            receipt='../published/'+tid+'.json',shots=shots,actions={'D':'默认视图'},
            audit=dict(updates=[c for c in r['changes'] if c['new']==0])))
    (page/'index.html').write_text(template,'utf8')
    (page/'data.js').write_text('window.ATOMIC='+json.dumps(list(groups.values()),ensure_ascii=False,allow_nan=False)+';','utf8')

if __name__=='__main__':build()
