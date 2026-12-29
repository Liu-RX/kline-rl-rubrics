"""Offline from judge inputs. Independent Flash splits human annotations, then matches paid losses."""
from .merge_run import HOME,read,save,run,ThreadPoolExecutor
from .merge_match import audit,paid,digest
from . import fresh_audit as qa
from .trio_lock import exclusive
import sys,time,os
name,mode=sys.argv[1:]
root=HOME/'trio200'/name
qa.D=root/'B'
qa.PAGES=read(root/'pages.json')
gold=read(root/'gold.json')
run.OUT=audit.OUT=root/'checks'/mode
run.configure()
os.environ.update(QC_REQUEST_TIMEOUT='240',QC_OUTPUT_LIMIT='18000')
def work(k):
    f=k+'.json'
    dest=run.OUT/'result'/f
    if dest.exists():return
    run.api.worker.key,run.api.worker.seq=k,0
    for i in range(4):
        try:
            if mode=='refs':
                notes=gold[k]['notes']
                r=run.api.ask("""把人工质检意见拆成可独立核对的具体故障，保留对象、操作、日期和影响。仅合并明确重复项。不添加推测，空泛无具体对象的差评、纯建议及正常描述不计。S0核心全错，S1严重误导、连续大面积遮挡、核心交互不可用，轻微或不明确为S2。只输出 {"issues":[{"issue":"具体故障","level":"S2"}]}。""",notes) if notes else {'issues':[]}
                assert isinstance(r['issues'],list) and all(t['issue'] and t['level'] in ('S0','S1','S2') for t in r['issues'])
            elif mode=='blind':r=qa.blind(k)
            else:
                d=read(qa.D/'reviewed/results'/f)
                # Both audit modes seal the same file. Never replace an existing seal.
                seal=qa.D/'seal'/f
                with exclusive(qa.D,'seal'):
                    if not seal.exists():save(seal,digest(d))
                    elif read(seal)!=digest(d):raise ValueError('review changed after sealing')
                if mode=='inspect':r=qa.inspect(k,d)
                elif mode=='matches':
                    items=read(root/'checks/refs/result'/f)['issues']
                    pairs=audit.align(k,[dict(why=t['issue']) for t in items],{},paid(d))
                    r=[dict(t,hit=p[1]) for t,p in zip(items,pairs)]
                else:raise ValueError(mode)
            save(dest,r)
            return
        except Exception as e:
            print('retry',k,type(e).__name__)
            if i==3:raise
            time.sleep(3)
with exclusive(run.OUT,'audit'), ThreadPoolExecutor(28) as pool:
    pending=set(qa.PAGES)
    tasks=[]
    while pending:
        producing=any((qa.D/flag).exists() for flag in ('auditing','reviewing','judging'))
        for k in list(pending):
            if mode=='refs' or (qa.D/('supplemental/B/'+k+'/observations.json' if mode=='blind' else 'reviewed/results/'+k+'.json')).exists():
                pending.remove(k)
                tasks.append(pool.submit(work,k))
        if not producing or not pending:break
        time.sleep(2)
    for t in tasks:t.result()
