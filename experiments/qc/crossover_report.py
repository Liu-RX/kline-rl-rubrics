"""Only this offline step joins human judgements. C and D reuse B objective rows."""
from .crossover import HOME,SOURCE,ROOT,pairs,save,read
from kline.generation.generate_kline_rubrics import DIMENSIONS,CAPS
from statistics import mean
from pathlib import Path
from html import escape
from collections import defaultdict,Counter
import os,csv,json,sys

def aggregate(dims,rows,groups=(),caps=()):
    assert len(rows)==len(dims) and set(dims)<=set(DIMENSIONS)|{'delivery'}
    bydim=defaultdict(list)
    for dim,r in zip(dims,rows):bydim[dim].append(r[0])
    weights={d:w for d,w in DIMENSIONS.items() if d in bydim}
    assert weights
    loss={i:(1-r[0])*weights[d]/len(bydim[d])/sum(weights.values())
          for i,(d,r) in enumerate(zip(dims,rows),1) if d in weights}
    weighted=1-sum(loss.values())
    seen=set()
    for g in groups:
        assert len(set(g))==len(g)>1 and not seen.intersection(g) and all(loss[i]>0 for i in g)
        seen.update(g)
        for i in sorted(g,key=loss.get,reverse=True)[1:]:loss[i]=0
    gate=min(bydim['delivery'],default=1)
    return dict(equal=mean(r[0] for r in rows),visual=mean(bydim['visual']) if bydim['visual'] else None,
                weighted=weighted*gate,capped=min([gate,1-sum(loss.values())]+[CAPS[c]/100 for c in caps]))

def cohort():
    pages=read(HOME/'manifest.json')
    ids={p['k']:k for k,p in pages.items()}
    inv={r['id']:r for r in csv.DictReader((ROOT.parent/'inventory.csv').open()) if r['id'] in ids}
    for p in pairs():
        if p['pass_id'] not in ids:continue
        a,b=ids[p['pass_id']],ids[p['fail_id']]
        assert pages[a]['q']==pages[b]['q']
        notes=[v for k,v in json.loads(inv[p['fail_id']]['artifact']).items() if k.endswith('_note') and v]
        yield pages[a]['q'],a,b,notes

def load(q,k,arm):
    rule=HOME/('A' if arm=='A' else 'B')/'rules'/(q+'.json')
    def result(a):return HOME/'results'/(a+k+'.json')
    if not rule.exists() or not result(arm).exists():return
    spec=read(rule)
    n=len(spec['agentSpec']['objective'])
    r=read(result(arm))
    rows=r['rows']
    if arm in 'CD':
        if not result('B').exists():return
        rows=read(result('B'))['rows'][:n]+rows
        assert list(r.get('rules',{}).values())==spec['agentSpec']['subjective']
    assert len(rows)==len(spec['dims'])
    return spec,rows,r.get('shots',[])

def inspect():
    for q,a,b,notes in cohort():
        print(q,notes)
        for k in (a,b):
            for arm in 'ABCD':
                z=load(q,k,arm)
                if not z:continue
                s,r,_=z
                print(arm+k,' '.join(f'{i}{d[0]} {x[1][:88]}' for i,(x,d) in enumerate(zip(r,s['dims']),1) if x[0]<1))
if __name__=='__main__' and 'inspect' in sys.argv:inspect()

def report():
    audit=read(Path(__file__).with_name('crossover_audit.json'))
    pages=read(HOME/'manifest.json')
    def link(path,title):
        assert path.is_file(),path
        from urllib.parse import quote
        return f'<a href="{quote(os.path.relpath(path,HOME))}" target="_blank" rel="noopener noreferrer">{escape(title)}</a>'
    blocks=[]
    metrics=defaultdict(list)
    totals=Counter()
    output={}
    for q,a,b,notes in cohort():
        review=audit[q]
        details=[]
        summary=[]
        totals['notes']+=len(notes)
        for arm in 'ABCD':
            scores=[]
            cards=[]
            for k in (a,b):
                spec,rows,shots=load(q,k,arm)
                dims=spec['dims']
                groups=review.get('groups',{}).get(arm+k,[])
                score=aggregate(dims,rows,groups)
                sensitivity=[r[:] for r in rows]
                for i in review.get('remove',{}).get(k,[]) if arm!='A' else []:
                    assert rows[i-1][0]==0
                    sensitivity[i-1][0]=1
                score['sensitivity']=aggregate(dims,sensitivity)['equal']
                scores.append(score)
                output[arm+k]=score
                if k==b:
                    for j,i in review['matches'].get(arm,[]):
                        assert 1<=j<=len(notes) and rows[i-1][0]<1
                        totals[arm]+=1
                elif score['equal']<1:totals[arm+'flag']+=1
                terms=spec['agentSpec']['objective']+spec['agentSpec']['subjective']
                cells=[]
                for i,(term,r,d) in enumerate(zip(terms,rows,dims),1):
                    evidence=''
                    if shots and d=='visual':
                        frame=next(s['action']['shot'] for s in shots if s['id']==r[2])
                        evidence=link(SOURCE/'evidence'/pages[k]['k']/(frame+'.jpg'),frame)
                    else:
                        folder=HOME/'runs'/(('A' if arm=='A' else 'B')+k)
                        if len(r)>3:folder=folder/'self'
                        pic=next(folder.glob(f'E{r[2]}.*'),None)
                        evidence=link(pic or (folder.parent/'self.json' if len(r)>3 else folder/'trace.json'),f'E{r[2]}')
                    cells.append(f'<li><b>R{i} · {d} · {r[0]}</b> {evidence} {escape(r[1])}<details><summary>验收条件</summary>{escape(term)}</details></li>')
                fail=''.join(c for c,r in zip(cells,rows) if r[0]<1)
                cards.append(f'<section><h4>{link(Path(pages[k]["path"]),"人工通过页" if k==a else "人工未通过页")} · {score["equal"]:.2%}</h4><ul>{fail or "无扣分"}</ul><details><summary>全部 {len(rows)} 条规则与判分</summary><ul>{"".join(cells)}</ul></details></section>')
            vals=[]
            for metric in scores[0]:
                x,y=[s[metric] for s in scores]
                gap=round(x-y,10)
                metrics[arm,metric].append(gap)
                vals.append(f'<td class="{"pos" if gap>0 else "neg" if gap<0 else ""}">{x*100:.2f} / {y*100:.2f}</td>')
            summary.append(f'<tr><td>{arm}</td>{"".join(vals)}</tr>')
            details.append(f'<details><summary>{arm} · {len(dims)} 条，其中视觉 {dims.count("visual")} 条</summary><div>{"".join(cards)}</div></details>')
        blocks.append(f'<article><h2>{q}　{link(Path(pages[a]["path"]),"通过产物")}　{link(Path(pages[b]["path"]),"未通过产物")}</h2><p>{escape(spec["query"])}</p><p>人工备注　{escape(" / ".join(notes))}</p><p>复核　{escape(review["note"])}</p><table><tr><th>版本</th><th>等权</th><th>纯视觉</th><th>五维</th><th>去重与上限</th><th>等权去误扣</th></tr>{"".join(summary)}</table>{"".join(details)}</article>')
    labels=dict(equal='等权',visual='纯视觉',weighted='五维',capped='去重与上限',sensitivity='等权去误扣')
    results=[]
    for (arm,m),gaps in metrics.items():
        counts=[sum((x>0)-(x<0)==t for x in gaps) for t in [1,0,-1]]
        gap=100*mean(map(abs,gaps))
        print(arm,m,counts,round(gap,2))
        results.append(f'<tr><td>{arm} · {labels[m]}</td><td>{" / ".join(map(str,counts))}</td><td>{gap:.2f}</td><td>{totals[arm]}/{totals["notes"]}</td><td>{totals[arm+"flag"]}/{len(gaps)}</td></tr>')
    print(totals)
    save(HOME/'scores.json',output)
    html="""<!doctype html><meta charset=utf-8><title>K线 · 同题对照</title><style>
    body{font:16px/1.65 system-ui;color:#20344b;background:#f0f5f7;margin:4% auto;max-width:1160px;padding:0 16px}
    article,header{background:white;padding:24px;margin:22px 0;border-radius:15px;overflow:auto}
    table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{text-align:left;padding:7px;border-bottom:1px solid #dde7ee}
    a,summary,.pos{color:#08766d}summary{cursor:pointer;padding:6px}.neg{color:#b34324}
    div{display:grid;grid-template-columns:1fr 1fr;gap:20px}section{min-width:0;overflow-wrap:anywhere}ul{padding-left:20px}
    @media(max-width:750px){div{display:block}}</style>
    <header><h1>K 线同题实验 · 6 题 12 页</h1>
    A　V1 生成与归档评测　 B　新版生成与相同评测　 C　B 客观分加增强视觉　 D　C 同图校准重判
    <p>每对按人工通过页 / 未通过页排列。绿色同向，橙色反向。人工标签仅针对视觉质检。命中按同页、同状态、同对象与同现象核对，只计实际扣分。通过页扣分不等于误报。后两列沿用各臂原始等权裁决。</p>
    <p>五维按行情 25、结果 33、交互 19、证据 13、视觉 10 分配，缺维重归一。去重取最大损失，本轮无严重上限触发。去误扣为人工事后敏感性分析，不参与模型评测。</p>
    <table><tr><th>实验</th><th>同向 / 平 / 反向</th><th>平均绝对分差</th><th>具体命中</th><th>通过页扣分</th></tr>"""
    (HOME/'index.html').write_text(html+''.join(results)+'</table></header>'+''.join(blocks))
if __name__=='__main__' and 'inspect' not in sys.argv:report()
