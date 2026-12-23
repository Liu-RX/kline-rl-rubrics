"""Blind investigation with optional evidence from a separate, repeatable browser probe."""
import argparse,json,re,shutil
from concurrent.futures import ThreadPoolExecutor
from .pangu import DATA,OUT,save
from .judge import investigate,aggregate,digest,CAT
from .tools import Tools
from .consistency import check,verify_scope


def seed(t,r,query):
    for j,page in enumerate(r['pages']):
        src=OUT/'panels'/r['id']/str(j)
        for e in json.loads((src/'log.json').read_text()):
            result=e.get('result',{})
            if result.get('page')!=page or (not j and (e['id']==1 or e['call']['tool']=='reset')):
                continue
            e.update(id=len(t.log)+1,session='offline probe '+str(j))
            image='probe'+str(e['id'])+'.png'
            shutil.copyfile(src/result['image'],t.folder/image)
            result.update(image=image)
            result.pop('before',None)
            if e['call']['tool']!='center_chart':
                result['after']=result['after'][:800]
            result['truncated']=True
            t.log.append(e)
    t.log.append(dict(id=len(t.log)+1,call=dict(tool='session'),
                      result=dict(info='上面为独立预采样。当前是新桌面会话，主页面初始状态，按需补查。')))
    t.call(dict(tool='table'))
    dates=list(dict.fromkeys(re.findall(r'\d{4}-\d\d-\d\d',query)))
    windows=re.findall(r'(\d{4}-\d\d-\d\d)\s*(?:至|到|~|—)\s*(\d{4}-\d\d-\d\d)',query)
    if len(set(windows))==1:
        dates=windows[0]
    if len(dates)==2 and dates[0]<dates[1]:
        for k,(meta,rows) in t.sources.items():
            if meta['count']<3 or meta['end']<dates[0] or meta['start']>dates[1]:
                continue
            basis='factor_end' if '前复权' in query and 'factor' in meta['fields'] else 'as_saved'
            t.call(dict(tool='math',series=k,start=dates[0],end=dates[1],basis=basis))


def run(r,trial,budget):
    home=DATA/'tasks'/r['id']/'workspace'
    out=OUT/trial/r['id']
    path=OUT/'rules'/(r['query_id']+'.json')
    spec=json.loads(path.read_text())
    version=spec.pop('version')
    if digest(spec)!=version or spec['questions'] or spec['catalog']!=digest(CAT):
        raise ValueError('invalid rubric')
    if (out/'decision.json').exists():
        if json.loads((out/'decision.json').read_text())['version']!=version:
            raise ValueError('stale decision, choose a new trial')
        return
    out.mkdir(parents=True,exist_ok=True)
    t=Tools(home/r['pages'][0],None,out,home)
    try:
        seed(t,r,spec['query'])
        answer=home/'final_answer.md'
        report=investigate(spec,t,'qwen4-max',budget,answer)
        check(report['rows'],t.log,answer.read_text())
        verify_scope(report['rows'],t.log,spec['query'],answer.read_text())
        report.update(aggregate(report['rows']))
        save(out/'decision.json',dict(version=version,**report))
        print(r['id'],round(report['coverage'],2),flush=True)
    finally:
        t.close()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--workers',type=int,default=5)
    p.add_argument('--budget',type=int,default=2)
    p.add_argument('--trial',default='judge')
    p.add_argument('--replicas',action='store_true')
    p.add_argument('--primary',action='store_true')
    a=p.parse_args()
    def job(r):
        try:
            if (r['primary'] or not a.primary) and not (r['primary'] and a.replicas):
                run(r,a.trial,a.budget)
        except Exception as e:
            print(r['id'],type(e).__name__,str(e)[:120],flush=True)
            return False
        return True
    with ThreadPoolExecutor(a.workers) as pool:
        raise SystemExit(int(not all(list(pool.map(job,sorted(json.loads((OUT/'cases.json').read_text()),key=lambda r:not r['primary']))))))
