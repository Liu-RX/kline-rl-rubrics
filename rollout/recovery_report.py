"""Offline paired scorecard. Labels are loaded only after all scoring outputs exist."""
from html import escape
from .metrics import QUESTIONS,load,write,OUT,summary,anchors,read
from .challenge import BASE

LABELS=dict(A='历史 V1',B='冻结初判',F='反例与独立复核',G='金融及单位裁决',H='交互实测裁决',I='页面证据限定 · 事后追加')

def build():
    cases=sorted((OUT/'B').glob('k*'))
    runs={a:{p.name:read(a,p.name) if a in 'AB' else load(BASE/p.name/(a+'.json')) for p in cases} for a in LABELS}
    for arm in runs.values():
        for v in arm.values():v["score"]=sum(r["score"] for r in v["rows"])/len(v["rows"])
    refs=anchors()
    initial={a:summary(v,refs) for a,v in runs.items()}
    for f in OUT.glob('supp_*.json'):
        for x in load(f):refs[x['key'],x['id']]=dict(x,visual=False)
    scores={a:summary(v,refs) for a,v in runs.items()}
    write(BASE/'metrics.json',dict(initial=initial,expanded=scores))
    html="""<!doctype html><html lang=zh><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>客观缺陷复查</title>
<style>body{background:#f3f6fa;color:#173447;font:16px/1.7 system-ui;margin:3% auto;max-width:1160px;padding:0 16px}section,details{background:white;padding:16px;border-radius:12px;margin:12px 0;overflow:auto}table{width:100%;white-space:nowrap;text-align:right;border-collapse:collapse}td,th{padding:9px;border-bottom:1px solid #dfe8ed}td:first-child,th:first-child{text-align:left}summary,a,b{color:#006d6d;cursor:pointer}small{color:#476171}h1,h2{margin:8px 0}strong{color:#b93919}</style>
<h1>客观缺陷复查 · 五题配对回放</h1>25 份交付，各阶段沿用同一份 B 初判和视觉分。逐项展开可查看反例、证据和历次判定。<section><table>
<tr><th>阶段</th><th>初查命中</th><th>补测后命中</th><th>补测后误扣</th><th>客观异分对</th><th>总分异分对</th></tr>"""
    for a,s in scores.items():
        print(a,initial[a]['hit'],s['hit'],s['fp'],s['objective_pairs'],s['different'])
        html+=f"<tr><td>{a} · {LABELS[a]}</td><td>{initial[a]['hit']}/16</td><td>{s['hit']}/20</td><td>{s['fp']}/143</td><td>{s['objective_pairs']}/50</td><td>{s['different']}/50</td></tr>"
    html+='''</table><p>每题 5 份产物，共 50 对。独立代理初查 154 个客观项，补测后 163 项。复查已知样本，未估计新题准确率。F 至 I 逐步累加。I 在观察 H 的漏检后追加。历史 A 与本轮环境不同。</p></section>'''
    for q in QUESTIONS:
        html+=f'<h2>{q}</h2>'
        for case in cases:
            k=case.name
            if not k.startswith(q+'__'):continue
            folder=BASE/k
            spec=load(case/'criteria.json')
            acts=load(folder/'actions.json')
            content=''
            for t in spec['items']:
                i=t['id']
                if t['visual']:continue
                rows={a:v[k]['rows'][i-1] for a,v in runs.items()}
                if all(r['score']==1 for r in rows.values()) and refs.get((k,i),{}).get('score',1)==1:continue
                content+=f'<p><b>#{i} {escape(t["statement"])}</b><br>'
                for a,r in rows.items():
                    content+=f'{a} <strong>0</strong>　' if not r['score'] else f'{a} 1　'
                content+='<br>'
                for a in ['A','B','I']:
                    r=rows[a]
                    content+=f'{a} · {escape(r["why"])}<br>'
                if (k,i) in refs:content+='独立抽查 · '+escape(refs[k,i]['why'])
            html+=f'<details><summary>{k}　{len(acts)} 个操作记录　终版客观扣分 {sum(not x["score"] for x in runs["I"][k]["rows"] if x["id"]<=sum(not t["visual"] for t in spec["items"]))}</summary>{content or "无客观扣分"}<p>'
            for name,label in [('first.png','首屏'),('paint.json','首绘复核'),('before.png','缩放前'),('panned.png','平移后'),('beyond.png','越过全景边界'),('again.png','再次放大'),('ledger.json','金融计算'),('limits.json','浮窗读数'),('review.json','初始反例'),('surface.json','页面定位'),('ui.json','视觉候选'),('I.json','完整终版')]:
                if (folder/name).exists():html+=f'<a target=_blank href="{k}/{name}">{label}</a>　'
            html+='<p><small>以下是操作后的截图，操作成功与否需要结合读数判断。视觉候选未经证实不扣分。</small><br>'
            for act in acts:
                if 'shot' in act:html+=f'<a target=_blank href="{k}/{act["shot"]}">{escape(act["name"])}</a>　'
            html+='</details>'
    (BASE/'index.html').write_text(html+'</html>')

if __name__=='__main__':build()
