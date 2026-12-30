"""Assemble the agent dashboard from traceable initial and reviewed decisions."""
import json,sys
from statistics import mean
from kline.agent.agent_review import HOME,OUT,read,save
from kline.legacy.loop_categories import annotate

def groups(held=False):
    if held:
        source=(OUT.parent/'loop/dashboard/data.js').read_text('utf8')
        return [q for q in json.JSONDecoder().raw_decode(source.split('window.ATOMIC=',1)[1])[0] if not q.get('debugNote')]
    source=(OUT/'dashboard/data.js').read_text('utf8')
    return json.JSONDecoder().raw_decode(source.split(' = ',1)[1])[0]

def product(q,r):
    t=r['run_id']
    base=HOME/'runs'/t
    first=read(base/'decision.json')
    challenge=read(base/'self.json')
    solo=read(HOME/'standalone'/(t+'.json'))
    standalone={str(i):x[1] for i,x in enumerate(solo['rows'][:len(q['rules']['objective'])],1) if not x[0]}
    review=read(base/'review.json')
    assert first['terms']==q['rules']['objective']+q['rules']['subjective']
    n=len(q['rules']['objective'])
    rows=[review['rows'].get(str(i),row) for i,row in enumerate(first['rows'],1)]
    logs=first['log']+review['log']
    def extra(tool,res):
        logs.append(dict(id=len(logs)+1,call=dict(tool=tool),result=res))
        return len(logs)
    bounds=len(first['log'])
    review_end=len(logs)
    if (base/'resolve.json').exists():
        final=read(base/'resolve.json')
        logs.extend(final['log'])
        review['plans'].extend(final['plans'])
        for k,row in final['rows'].items():
            rows[int(k)-1]=row
    if (base/'export.json').exists():
        export=read(base/'export.json')
        assert export['parent']==challenge['digest']
        i=export['index']
        v,why,idx=export['row']
        standalone[str(i)]=why
        rows[i-1]=[v,why,extra('download',export['log'][idx-1]['result'])]
    if (base/'conflicts.json').exists():
        conflicts=read(base/'conflicts.json')
        for k,(value,reason) in conflicts['rows'].items():
            i=int(k)-1
            if not value and not rows[i][0] and (not (base/'export.json').exists() or int(k)!=export['index']):
                rows[i]=[0,reason,extra('conflict',conflicts['required'][k])]
    root=HOME if q.get('debugNote') else OUT.parent/'loop'
    probes=read(root/'probes'/(t+'.json'))
    crops={x['crop']:x for group in probes.values() for x in group if 'crop' in x}
    if crops:
        focused=read(base/'focus.json')
        ref=extra('inspect',dict(image=focused['image'],overlaps=list(crops.values())))
        if focused['score']<=rows[n][0]:
            rows[n]=[focused['score'],focused['reason'],ref]
    shots={}
    actions={}
    trace=[]
    for x in logs:
        ident=x['id']
        call=x['call']
        res=x['result']
        name=call.get('tool','invalid')
        img=res.get('image') if isinstance(res,dict) else None
        src=None
        if img:
            if name=='archive':
                src=('../../atomic/release/' if q.get('debugNote') else '../../loop/shots/')+t+'/'+img
            elif name=='inspect':
                src=('../shots/' if q.get('debugNote') else '../../loop/shots/')+t+'/'+img
            else:src='../runs/'+t+'/'+('resolve/' if ident>review_end else 'review/' if ident>bounds else '')+img
            assert (HOME/'dashboard'/src).resolve().is_file(),src
            key=f'E{ident} · {name}'
            shots[key]=src
            actions[key]=call
        trace.append(dict(id=ident,call=call,image=src,error='error' in res,summary=str(res)[:220] if name!='read' else str(res.get('error',res.get('path','')))))
    assert all(row[2] in range(1,len(logs)+1) and not trace[row[2]-1]['error'] for row in rows)
    shots['D']=next(iter(shots.values()))
    actions['D']='首次浏览器截图'
    for k in crops:shots['局部 · '+k]=('../shots/' if q.get('debugNote') else '../../loop/shots/')+t+'/'+k
    changes=[i for i,(a,b) in enumerate(zip(first['rows'],rows),1) if a[0]!=b[0]]
    info=dict(steps=trace,plans=first['plans'],reviewPlans=review['plans'],firstCount=bounds,
              standalone=standalone,soloScore=solo['score'],selfPlans=challenge['plans'],hasExport=(base/'export.json').exists(),
              conflicts=(base/'conflicts.json').exists(),resolved=(base/'resolve.json').exists(),
              reviewed=len(review['required']),feedback=review['feedback'],blind=review['blind'],
              first=first['rows'],changed=changes,model=first['model'])
    r.update(agent=info,shots=shots,actions=actions,rows=rows,before=r['score'],
             score=mean(x[0] for x in rows),receipt='../published/'+t+'.json',
             audit=dict(updates=changes))
    save(HOME/'published'/(t+'.json'),dict(rows=rows,score=r['score'],rules=q['rules'],agent=info))
    for key in ['screen','firstPass','changes','plots','series','note','blind','facts','rules']:
        r.pop(key,None)

def publish(held=False):
    qs=groups()+ (groups(True) if held else [])
    for q in qs:
        if q['group']=='dev':q['debugNote']=True
        annotate(q)
        save(HOME/'rules'/(q['id']+'.json'),q['rules'])
        for r in q['runs']:product(q,r)
    rows=[r for q in qs for r in q['runs']]
    print('runs',len(rows),'mean',mean(r['score'] for r in rows),'perfect',sum(r['score']==1 for r in rows))
    page=HOME/'dashboard'
    page.mkdir(exist_ok=True)
    template=(OUT.parent/'loop/dashboard/index.html').read_text('utf8')
    template=template.replace('<a href="../../agent/dashboard/index.html">新版 Agent 调试集</a>','<a href="../report.md">调试报告</a>')
    template=template.replace('<a href="#overview">总览','<a href="../../trio/dashboard/index.html">三模型对照</a><a href="#overview">总览')
    template=template.replace('视觉复核','自主取证').replace('href="pipeline.css"','href="../../loop/dashboard/pipeline.css"')
    template=template.replace('src="app.js"','src="../../loop/dashboard/app.js"></script><script defer src="app.js"')
    if not held:
        a=template.index('<div class="group-filter" role="group"')
        template=template[:a]+template[template.index('<div class="group-filter" id="group-filter"',a):]
    (page/'index.html').write_text(template,'utf8')
    (page/'data.js').write_text('window.LOOP=true;window.ATOMIC='+json.dumps(qs,ensure_ascii=False,allow_nan=False)+';','utf8')

if __name__=='__main__':publish('--held' in sys.argv)
