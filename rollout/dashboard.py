"""Build a local offline comparison. Screenshots remain relative to the page."""
import json
from .metrics import ARMS, QUESTIONS, OUT, TITLES, results, summary, read, load, write

def build():
    runs,refs=results()
    table={a:summary(d,refs) for a,d in runs.items() if d}
    supplemental={(r['key'],r['id']):dict(r,visual=False) for p in OUT.glob('supp_*.json') for r in load(p)}
    expanded={**refs,**supplemental}
    for a,v in table.items():
        v['expanded']={k:n for k,n in summary(runs[a],expanded).items() if k in ('hit','bad','fp','good')}
    audits={p.stem:load(p) for p in (OUT/'buttons').glob('*.json')}
    for a,s in table.items():
        if a=='A':continue
        m=[v for d in audits.values() for v in d['arms'][a]]
        s.update(buttons=len(m),tried=sum(bool(v) for v in m))
    questions={}
    repeats={}
    for q in QUESTIONS:
        k=q+'__r01'
        original=load(OUT/'B'/k/'criteria.json')
        expert=load(OUT/'E'/k/'criteria.json')
        questions[q]=dict(visual=[i['id'] for i in original['items'] if i['visual']],query=original['query'],items=[
            [i['statement'],j['statement'],j['dimension']] for i,j in zip(original['items'],expert['items'])])
        repeat=read('R',k)
        if repeat and k in runs['C']:
            old=runs['C'][k]['rows']
            changes=[[r['id'],r['score'],t['score'],r['why'],t['why']] for r,t in zip(old,repeat['rows']) if r['score']!=t['score']]
            repeats[k]=dict(count=len(old),changes=changes,delta=sum(t-r for _,r,t,*_ in changes)/len(old))
    write(OUT/'metrics.json',table)
    write(OUT/'repeats.json',repeats)
    data=dict(runs=runs,table=table,supp={f'{k}/{i}':v for (k,i),v in supplemental.items()},refs={f'{k}/{i}':v for (k,i),v in refs.items()},
              questions=questions,repeats=repeats,titles=TITLES,buttons=audits)
    html=__import__('pathlib').Path(__file__).with_name('dashboard.html').read_text()
    (OUT/'index.html').write_text(html.replace('/*DATA*/',json.dumps(data,ensure_ascii=False).replace('<','\\u003c')))

if __name__=='__main__':build()
