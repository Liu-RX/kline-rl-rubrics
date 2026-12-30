"""Frozen V1 visual experiment and independent review of previous six deliveries."""
from .paired_capture import HOME,delivery_root,ROOT,V1,KEYS,read,save
from . import full_agent as api
from .root_review import review,cluster
from .geometry import candidates
from .extended import extra
from .evidence import axis_review,clipped_dates
from concurrent.futures import ThreadPoolExecutor,as_completed
from kline.generation.generate_kline_rubrics_llm import Services
from kline.scoring.visual_pass import grade
import sys,time,traceback

SOURCE=HOME

def six(key,out):
    dest=api.OUT/'sprint-flash'/'supplement'
    folder=dest/key
    d=read(dest/(key+'.json'))
    raw=read(folder/'expanded.json')['rows'][:len(d['rules'])]
    props=[dict(rule=i,why=r[1],ref=r[2]) for i,r in enumerate(raw,1) if r[0]<1]
    for c in d['checks']:
        v,why,ref=c['row']
        if v<1:props.append(dict(rule=list(d['rules']).index(c['target'])+1,why=why,ref=ref))
    images={s['id']:next(folder.glob(f"E{s['id']}.*")) for s in d['shots']}
    for p in props:p['action']=next(s['action'] for s in d['shots'] if s['id']==p['ref'])
    review(api.ask,read(api.OUT/'rules'/(key+'.json'))['query'],list(d['rules'].values()),props,images,out)

def evidence(folder):
    states=read(folder/'frames.json')
    hints=candidates(folder,True)
    if (folder/'sweep.json').exists():hints+=extra(folder)
    for h in list(axis_review(states,True))[:1]:
        hints.append(dict(h['evidence'],shot=h['shot']))
    clips=[dict(t,shot=s) for s,v in states.items() if s in ('rest','panRest') or s.startswith('wheel') for t in clipped_dates(v)]
    if clips:hints.append(max(clips,key=lambda x:x['pixels']))
    names=list(dict.fromkeys(['initial','rest','priceL','priceR','volume','wheel0','panRest','narrow']+[h['shot'] for h in hints]))
    return [dict(id=i,call=dict(tool='frame',shot=s),result=dict(image=s+'.jpg',review_only=[h for h in hints if h['shot']==s]))
            for i,s in enumerate(names,1) if (folder/(s+'.jpg')).exists()]

def paired(k,out):
    q=k.split('__')[0]
    query=(delivery_root()/'queries'/(q+'.txt')).read_text()
    rules=read(V1/'rules'/(q+'.json'))
    v=read(V1/'standalone'/(k+'.json'))
    visual=rules['subjective']
    assert rules['objective']+visual==v['terms']
    folder=SOURCE/'geometry'/k
    dest=HOME/'enhanced'/(k+'.json')
    if not dest.exists():
        if HOME==SOURCE:
            events=evidence(folder)
        else:
            shots=read(SOURCE/'enhanced'/(k+'.json'))['shots']
            events=[dict(id=s['id'],call=s['action'],result=dict(image=s['action']['shot']+'.jpg',review_only=s['hints'])) for s in shots]
        extras=[]
        def judge(prompt,payload,imgs):
            ans=api.ask(prompt+' 若同一条规则发现多个独立缺陷，rows中写最严重的一项，其余独立缺陷在顶层extra数组追加，每个格式为 {"rule":1,"ref":2,"why":"具体损失","value":0.5}。无则置空数组。逐图核实hints提示的相交、压字和裁切，位置为视口像素，可能误判。只按题面与原规则判定。narrow为480像素，wheel和zoom为缩放，panRest为拖动，priceL/R为悬停。',payload,imgs)
            extras.clear()
            for x in ans.get('extra',[]):
                if x['rule'] not in range(1,len(visual)+1) or x['ref'] not in {e['id'] for e in events} or x['value'] not in (0,.5) or not x['why']:raise ValueError('invalid extra')
                if ans['rows'][str(x['rule'])][0]>x['value']:raise ValueError('place worst defect in rows')
                extras.append(x)
            return ans
        grade(judge,query,dict(enumerate(visual,1)),events,folder,v['rows'][:-len(visual)],len(visual),dest)
        save(dest,dict(read(dest),extra=extras))
    d=read(dest)
    actions={s['id']:s['action'] for s in d['shots']}
    images={i:folder/(a['shot']+'.jpg') for i,a in actions.items()}
    props=[dict(rule=i,why=r[1],ref=r[2],action=actions[r[2]]) for i,r in enumerate(d['rows'],1) if r[0]<1]
    props.extend(dict(rule=x['rule'],ref=x['ref'],why=x['why'],action=actions[x['ref']]) for x in d['extra'])
    review(api.ask,query,visual,props,images,out)

def run(k):
    api.worker.key,api.worker.seq=k,0
    out=HOME/'review'/(k+'.json')
    final=HOME/"roots"/out.name
    if final.exists():return
    for attempt in range(2):
        try:
            if not out.exists():(paired if k in KEYS else six)(k,out)
            cluster(api.ask,read(out),final)
            print('done',k,flush=True)
            return
        except Exception:
            traceback.print_exc()
            if attempt:raise
            time.sleep(3)

if __name__=='__main__':
    if sys.argv[1]=='--repeat':
        num=int(sys.argv[2])
        assert num in (2,3)
        HOME=SOURCE/f'repeat{num}'
        sys.argv[1:]=sys.argv[3:] or KEYS
        if not set(sys.argv[1:])<=set(KEYS):raise ValueError('unknown delivery')
    api.model='gemini-3.8-flash'
    api.home=HOME
    cfg=dict(x.strip().split('=',1) for x in (ROOT.parent/'model_config').read_text().splitlines() if x.startswith('model_'))
    api.client=Services(cfg['model_url'].rstrip('/'),cfg['model_key'],'','')
    with ThreadPoolExecutor(4) as pool:
        tasks=[pool.submit(run,k) for k in sys.argv[1:]]
        for f in as_completed(tasks):f.result()
