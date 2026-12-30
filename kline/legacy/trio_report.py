"""Benchmark binary issue detection; keep original three-level scores for browsing."""
from collections import Counter
from statistics import mean,median
from itertools import combinations
import csv,json
from kline.legacy.trio_judge import BASE,HOME,MODELS,read,save,prompt_templates
from kline.agent.agent_publish import groups,annotate

NAMES=list(MODELS)+['任一命中','至少两票','三票一致']
PAIRS=list(combinations(range(3),2))
POLICIES=NAMES+[NAMES[a]+' + '+NAMES[b] for a,b in PAIRS]+['客观并集＋视觉两票','客观两票＋视觉并集']

def merge(values,visual):
    low,mid,high=sorted(values)
    return [*values,low,mid,high,*[min(values[a],values[b]) for a,b in PAIRS],
            mid if visual else low,low if visual else mid]

def metrics(pairs):
    counts=Counter((v<1,y<1) for v,y in pairs)
    tp,fp,fn,tn=(counts[k] for k in ((True,True),(True,False),(False,True),(False,False)))
    def ratio(a,b):return a/b if b else None
    n=tp+tn+fn+fp
    return dict(total=n,tp=tp,fp=fp,fn=fn,tn=tn,flags=tp+fp,precision=ratio(tp,tp+fp),
                recall=ratio(tp,tp+fn),miss=ratio(fn,tp+fn),fpr=ratio(fp,fp+tn),
                accuracy=ratio(tp+tn,n),f1=ratio(2*tp,2*tp+fp+fn))

def compare(entries):
    return [dict(name=name,**metrics((row['values'][i],row['ref']) for row in entries))
            for i,name in enumerate(POLICIES)]

def extra(entries,base,policy=3):
    # Count recovered reference positives and new false alarms on exactly the same units.
    diff=[x for x in entries if x['values'][base]==1 and x['values'][policy]<1]
    good=sum(x['ref']<1 for x in diff)
    return dict(found=good,alerts=len(diff),false=len(diff)-good)

def collect(partial=False):
    result=[]
    for q in groups():
        q['debugNote']=True
        annotate(q)
        terms=q['rules']['objective']+q['rules']['subjective']
        n=len(q['rules']['objective'])
        runs=[]
        for r in q['runs']:
            t=r['run_id']
            paths=[BASE/k/t/'verdict.json' for k in MODELS]
            if partial and not all(p.exists() for p in paths):continue
            data=[read(p) for p in paths]
            if len({d['fingerprint'] for d in data})!=1:raise ValueError('evidence drift '+t)
            ref=read(HOME/'published'/(t+'.json'))
            if ref['rules']!=q['rules']:raise ValueError('rubrics drift '+t)
            checks=[]
            for d,m in zip(data,MODELS.values()):
                assert d['model']==m and len(d['rows'])==len(terms) and any('error' not in x['result'] for x in d['log'])
                checks.append(dict(plans=d['plans'],tools=[dict(call=x['call'],failed='error' in x['result']) for x in d['log']]))
            rows=[]
            for i,term in enumerate(terms):
                values=merge([d['rows'][i][0] for d in data],i>=n)
                rows.append(dict(id=i+1,category=q['categories'][i],visual=i>=n,term=term,
                                 values=values,reasons=[d['rows'][i][1] for d in data],
                                 ref=ref['rows'][i][0],note=ref['rows'][i][1],votes=sum(v<1 for v in values[:3])))
            scores=[mean(row['values'][i] for row in rows) for i in range(len(POLICIES))]
            shots={'默认':'../../agent/shots/'+t+'/default.png',
                   '主图':'../../atomic/release/'+t+'/D.png','窄屏':'../../atomic/release/'+t+'/N.png'}
            for model,d in zip(MODELS,data):
                for x in d['log']:
                    res=x['result']
                    if isinstance(res,dict) and res.get('image'):
                        key=model+' '+res['image']
                        shots[key]='../'+model+'/'+t+'/'+res['image']
            for x in read(HOME/'probes'/(t+'.json'))['default']:
                if 'crop' in x:shots['局部 '+x['crop']]='../../agent/shots/'+t+'/'+x['crop']
            runs.append(dict(id=t,rows=rows,scores=scores,ref=ref['score'],checks=checks,
                             links=r['links'],shots=shots))
        if runs:result.append(dict(id=q['id'],title=q['title'],query=q['query'],ticker=q['ticker'],runs=runs,
                                   atomic=q['atomic'],mapping=q['mapping'],methods=[c['method'] for c in q['checks']]))
    return result

def summarize(qs):
    runs=[r for q in qs for r in q['runs']]
    entries=[x for r in runs for x in r['rows']]
    units=[dict(values=[min(x['values'][i] for x in r['rows']) for i in range(len(POLICIES))],
                ref=min(x['ref'] for x in r['rows'])) for r in runs]
    scopes={'全部条目':entries,'客观':[x for x in entries if not x['visual']],
            '视觉':[x for x in entries if x['visual']],'按产物':units}
    scopes.update({key:[x for x in entries if x['category']==key] for key in dict.fromkeys(x['category'] for x in entries)})
    return dict(models=MODELS,policies=POLICIES,metrics={k:compare(v) for k,v in scopes.items()},
                marginal=[extra(entries,i) for i in range(3)],
                votes=[dict(votes=i,n=sum(x['votes']==i for x in entries),
                         positive=sum(x['votes']==i and x['ref']<1 for x in entries)) for i in range(4)],
                meanScores=[mean(r['scores'][i] for r in runs) for i in range(len(POLICIES))],
                meanRef=mean(r['ref'] for r in runs),products=len(runs))

if __name__=='__main__':
    qs=collect()
    summary=summarize(qs)
    save(BASE/'summary.json',summary)
    print([(m['name'],m['tp'],m['fp'],m['fn']) for m in summary['metrics']['全部条目']])
    folder=BASE/'dashboard'
    folder.mkdir(exist_ok=True)
    (folder/'data.js').write_text('window.TRIO='+json.dumps(dict(summary=summary,queries=qs,prompts=prompt_templates()),ensure_ascii=False,allow_nan=False)+';','utf8')
    with (BASE/'comparison.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        out=csv.writer(stream)
        out.writerow(['题目','产物','编号','分类','规则',*POLICIES,'参照分','票数','并集对照',*[k+'依据' for k in MODELS],'参照依据'])
        for q in qs:
            for r in q['runs']:
                for x in r['rows']:
                    verdict=('命中' if x['votes'] else '漏筛') if x['ref']<1 else ('误报' if x['votes'] else '通过')
                    fields=[q['title'],r['id'],x['id'],x['category'],x['term'],*x['values'],x['ref'],x['votes'],verdict,*x['reasons'],x['note']]
                    out.writerow(["'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v for v in fields])
