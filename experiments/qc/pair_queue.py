"""Consume locally ready deliveries while the private archive is being read."""
import os,sys,time
from .human_pairs import HOME,ROOT,api,Services,read,pairs,prepare,retry,report
from concurrent.futures import ThreadPoolExecutor,as_completed

def alive(pid):
    try:os.kill(pid,0)
    except ProcessLookupError:return False
    return True

def main(fetch,first):
    api.model='gemini-3.8-flash'
    api.home=HOME
    cfg=dict(x.strip().split('=',1) for x in (ROOT.parent/'model_config').read_text().splitlines() if x.startswith('model_'))
    api.client=Services(cfg['model_url'].rstrip('/'),cfg['model_key'],'','')
    prepare()
    paths=read(HOME/'inputs.json')
    tasks={p[field]:p['题面预览'] for p in pairs() for field in ('pass_id','fail_id')}
    attempted=set()
    with ThreadPoolExecutor(3) as pool:
        while True:
            importing=alive(fetch)
            active=alive(first)
            waiting=[]
            for k,q in tasks.items():
                if k in attempted or (HOME/'results'/(k+'.json')).exists():continue
                path=paths[k]
                if active and any(p['fail_id']==k for p in pairs()):continue
                if not os.path.isfile(path) or (importing and time.time()-os.stat(path).st_mtime<60):continue
                waiting.append(pool.submit(retry,(k,q)))
                attempted.add(k)
            for f in as_completed(waiting):
                f.result()
                report()
            report()
            n=sum((HOME/'results'/(k+'.json')).exists() for k in tasks)
            print('scored',n,'of',len(tasks),flush=True)
            if n==len(tasks) or not (importing or active):break
            time.sleep(45)
if __name__=='__main__':main(*map(int,sys.argv[1:]))
