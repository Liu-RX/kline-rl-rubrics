"""Offline review: reapply checks to original model submissions, never rewrite raw runs."""
import json
from collections import Counter
from html import escape as h
from .pangu import OUT,DATA,save
from .judge import partial,aggregate
from .consistency import check,verify_scope


def read(p):
    return json.loads(p.read_text())


def audit(case):
    key=case['id']
    root=OUT/'rerun'/key
    spec=read(OUT/'rules'/(case['query_id']+'.json'))
    old=read(OUT/'judge'/key/'decision.json')
    raw=read(root/'decision.json')
    if not old['version']==spec['version']==raw['version']:
        raise ValueError('mismatched versions '+key)
    detail=read(root/'trace.json')
    log=detail['log']
    # Reconstruct which screenshots actually reached the judge at each turn.
    seen=set()
    delivered=[e for e in log if 'image' in e.get('result',{})]
    seen.update(e['id'] for e in delivered[-7:])
    boundary=next(e['id'] for e in log if e['call']['tool']=='answer')
    seen.update(e['id'] for e in [entry for entry in delivered if entry['id']<boundary][-7:])
    if all('imageIds' in h for h in detail['history']):
        seen={i for h in detail['history'] for i in h['imageIds']}
    elif len(detail['history'])>2:
        raise ValueError('cannot infer images across multiple tool rounds')
    report=partial(spec['items'],detail['history'][-1]['answer']['rows'],log,seen)
    answer=(DATA/'tasks'/key/'workspace/final_answer.md').read_text()
    check(report['rows'],log,answer)
    verify_scope(report['rows'],log,spec['query'],answer)
    report.update(aggregate(report['rows']))
    save(OUT/'checked'/(key+'.json'),dict(report,version=spec['version']))
    return old,report,log,spec


def build():
    counts=Counter()
    tools=Counter()
    old_counts=Counter()
    cases=read(OUT/'cases.json')
    entries=[]
    for case in cases:
        key=case['id']
        if not (OUT/'rerun'/key/'decision.json').is_file():
            continue
        before,now,log,spec=audit(case)
        path='rerun/'+key+'/'
        images={e['id']:path+e['result']['image'] for e in log if 'image' in e.get('result',{})}
        answer=next(e['id'] for e in log if e['call']['tool']=='answer')
        tools.update(e['call']['tool'] for e in log if e['id']>answer)
        counts['cases']+=1
        counts['followup']+=int(len(log)>answer)
        counts['answer_cited']+=int(any(answer in r['evidence'] for r in now['rows']))
        counts['runtime_errors']+=int(any(e.get('result',{}).get('errors') for e in log))
        counts['math_cases']+=int(any(e['call']['tool']=='math' and 'result' in e for e in log))
        counts['complete']+=int(now['mean'] is not None)
        counts['failed_gate_cases']+=int(bool(now['failed_gates']))
        marks=[]
        for a,b in zip(before['rows'],now['rows']):
            assert a['id']==b['id']
            for r,c in [(a,old_counts),(b,counts)]:
                c['items']+=1
                c['resolved']+=int(r['score'] is not None)
                c['zero']+=int(r['score']==0)
                c['held']+=int('original_score' in r)
                if r['kind']=='math':
                    c['math_items']+=1
                    c['math_resolved']+=int(r['score'] is not None)
            counts['flip']+=int({a['score'],b['score']}=={0,1})
            counts['newly_resolved']+=int(a['score'] is None and b['score'] is not None)
            counts['newly_unresolved']+=int(b['score'] is None and a['score'] is not None)
            refs=' '.join(f'<a href="{images[n]}" target="_blank">图{n}</a>' if n in images
                          else f'{n}·{h(log[n-1]["call"]["tool"])}' for n in b['evidence'])
            mark=lambda x:'待核' if x is None else str(x)
            cls='pending' if b['score'] is None else 'fail' if b['score']==0 else 'pass'
            marks.append(f"""<tr class="{cls}"><td>{h(b['ref'])} {'★' if b['gate'] else ''}<br>{b['dimension']}</td>
            <td>{h(b['statement'])}</td><td>{mark(a['score'])} → <b>{mark(b['score'])}</b></td>
            <td>{h(b['why'])}<br><small>{refs}</small></td></tr>""")
        gallery=''.join(f'<a href="{src}" target="_blank"><img loading="lazy" src="{src}" alt="截图{n}"><br>{n} {h(log[n-1]["call"]["tool"])}</a>' for n,src in images.items())
        flag=' '.join(['gate' if now['failed_gates'] else '', 'unknown' if now['unresolved'] else ''])
        entries.append(f"""<details class="{flag}"><summary>{key}　{'主样本' if case['primary'] else '复本'}　已决 {now['coverage']:.0%}　未决 {len(now['unresolved'])}　核心零分 {len(now['failed_gates'])}</summary>
        <p>{h(spec['query'])}</p><a href="rules/{case['query_id']}.json">规则</a> · <a href="{path}trace.json">评测工具记录</a> · <a href="checked/{key}.json">复核结果</a>
        <div class="shots">{gallery}</div><table><thead><tr><th>维度</th><th>判据</th><th>初轮 → 复核</th><th>理由与证据</th></tr></thead>{''.join(marks)}</table></details>""")
    result=dict(second=counts,first=old_counts,followup_tools=tools)
    save(OUT/'summary.json',result)
    print(json.dumps(result,ensure_ascii=False))
    (OUT/'index.html').write_text(f"""<!doctype html><html lang=zh><meta charset=utf-8><title>K 线交付复核</title>
<style>body{{font:15px/1.6 system-ui;background:#f5f6f8;color:#172c40;max-width:1300px;margin:40px auto;padding:0 4%}}
details{{background:white;padding:14px;margin:9px 0;border-radius:8px}}summary{{font-weight:600;cursor:pointer}}
table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;vertical-align:top;padding:10px;border-bottom:1px solid #eee}}
td:nth-child(2){{width:40%}}td:nth-child(3){{white-space:nowrap}}.pending{{background:#fff7df}}.fail{{background:#fff0ef}}
.shots{{overflow:auto;display:flex;gap:8px;margin:14px 0}}img{{height:130px}}a{{color:#00736e}}input,select{{padding:9px;border-radius:6px;border:1px solid #ccc}}</style>
<h1>K 线交付复核 · {counts['cases']} / {len(cases)}</h1>
<p>已决 {counts['resolved']} / {counts['items']} 项　引用最终回复 {counts['answer_cited']} 份　运行异常 {counts['runtime_errors']} 份　完整判定 {counts['complete']} 份</p>
<p>★ 核心项　红色为零分，黄色待复核。初轮与复核轮的补查预算不同。没有人工金标，已决比例不代表正确率。</p>
<input id="q" placeholder="检索题号、标的或判据"><select id="f"><option value="">所有交付</option><option value="gate">核心零分</option><option value="unknown">有未决项</option></select>
{''.join(entries)}
<script>const q=document.querySelector('#q'),f=document.querySelector('#f');q.oninput=f.onchange=()=>document.querySelectorAll('details').forEach(d=>d.hidden=!d.textContent.toLowerCase().includes(q.value.toLowerCase())||(f.value&&!d.classList.contains(f.value)))</script></html>""")


if __name__=='__main__':
    build()
