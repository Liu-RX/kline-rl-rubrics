"""Run the eight questions and independent proposal review against captured frames."""
from .real50_grade import *
from .mandatory import inspect as eight, RULES, VERIFY
from .root_review import review
import shutil
NAMES='initial priceL priceR volL volR zoom drag panRest wheel1 wheel3 wheel6 bottom narrow'.split()
def one(k):
    src=OUT/'instrumented'/k
    folder=OUT/'eight'/k
    dest=folder/'review.json'
    if dest.exists():return
    folder.mkdir(exist_ok=True,parents=True)
    for _ in range(600):
        if (src/'dates.json').exists():break
        time.sleep(1)
    else:return
    shots=[];images={}
    for n in NAMES:
        if not (src/(n+'.jpg')).exists():continue
        i=len(shots)+1
        images[i]=folder/f'E{i}.jpg'
        if not images[i].exists():os.link(src/(n+'.jpg'),images[i])
        shots.append(dict(id=i,hints=[],action=dict(tool='frame',shot=n)))
    api.worker.key,api.worker.seq=k,0
    q=pages[k]['query']
    for _ in range(3):
        try:
            f=folder/'eight.json'
            a=read(f) if f.exists() and 'extra' in read(f) else eight(api.ask,q,RULES,shots,folder)
            props=[]
            for i,r in enumerate(a['rows'],1):
                if r[0]<1:props.append(dict(rule=i,ref=r[2],why=r[1],action=shots[r[2]-1]['action']))
            for e in a['extra']:props.append(dict(rule=e['rule'],ref=e['ref'],why=e['why'],action=shots[e['ref']-1]['action']))
            def verify(prompt,payload,pics):
                payload['objective_losses']=[]
                return api.ask(prompt+VERIFY,payload,pics)
            review(verify,q,list(RULES.values()),props,images,dest)
            return
        except Exception as e:print('retry',k,type(e).__name__,str(e)[:50] if isinstance(e,(ValueError,KeyError)) else '',flush=True)
if __name__=='__main__':
    api.home=OUT/'eight'
    with ThreadPoolExecutor(50) as ex:list(ex.map(one,pages))
