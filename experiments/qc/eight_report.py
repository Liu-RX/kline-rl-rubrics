"""Post-hoc human matching only. Never loaded by generation or evaluation."""
import os
from collections import Counter
from html import escape as esc
from urllib.parse import quote
from pathlib import Path
from .eight_run import OUT,read,save
from .issue_report import rows
from .crossover_report import cohort
from kline.legacy.human_qc import ORIGINAL_RULES as RULES

# Human issue number -> group number (including rejected groups), both one-based.
fixed={'h03':{1:3,4:1},'n11':{2:3,3:5,4:4},'n04':{2:2},'h09':{1:5,2:1,3:2,4:7}}
fresh={**fixed,'h03':{1:1,4:3},'h09':{1:1,2:8,3:5,4:3},
       'fa6f6d1a80':{2:1},'819db7109e':{1:1},'0f6199796d':{1:1}}
# Independent screenshot review before looking at human labels.
clear={'0f6199796d':[1],'6c3e940758':[1],'789d65dead':[2],'d838e6d156':[2],'fa6f6d1a80':[1,3]}
border={'0f62eee69b':[1],'819db7109e':[1],'6c3e940758':[2]}

def link(p,label):
    assert p.is_file(),p
    return f'<a target="_blank" rel="noopener" href="{quote(os.path.relpath(p,OUT))}">{esc(label)}</a>'

def render():
    pages=read(OUT/'pages.json')
    old=read(Path(__file__).with_name('six_review.json'))
    counts=Counter()
    def panel(k,label,notes,control=False):
        page=pages[k]
        base=OUT/('fixed' if control else 'final')
        result=base/'results'/f'{k}.json'
        d=read(result)
        folder=OUT/('fixed' if control else 'visual')/'supplement'/k
        def shot(i):return link(next(folder.glob(f'E{i}.*')),f'E{i}')
        m=d['mandatory']
        assert m['rules']==RULES and len(m['rows'])==8
        assert len(d['rows'])==9 and len(d['objective'])==len(d['objectiveTerms'])
        match=(fixed if control else fresh).get(k,{})
        key='固定' if control else '原集' if k in old else '扩展'
        counts[key+'页']+=1
        counts[key+'命中']+=len(match)
        counts[key+'问题']+=len(notes)
        counts[key+'必答']+=8
        assert all(1<=i<=len(notes) and d['groups'][g-1]['value']<1 for i,g in match.items())
        tips=[]
        for i,n in enumerate(notes,1):
            text='未命中' if i not in match else f'命中 #{match[i]}'
            if k=='h09' and i==1:text+=' · 标注压柱存疑'
            if k=='fa6f6d1a80' and i==2:text+=' · 仅证实低点'
            tips.append(f'<p><b>{text}</b>　{esc(n)}</p>')
        groups=[]
        for i,g in enumerate(d['groups'],1):
            state='驳回' if g['value']==1 else f"保留 {g['value']}"
            if key=='扩展' and g['value']<1:
                audit='成立' if i in clear.get(k,[]) else '边界' if i in border.get(k,[]) else '建议撤销'
                counts[audit]+=1
                state+=f' · 盲审{audit}'
            groups.append(f'<p>#{i}　{state}　{shot(g["ref"])}　{esc(g["why"])}</p>')
        answers=[]
        for (code,rule),raw,row in zip(d['rules'].items(),m['rows']+[None],d['rows']):
            first=f'<p>初审 {raw[0]}　{shot(raw[2])}　{esc(raw[1])}</p>' if raw else ''
            answers.append(f'<p><b>{code}</b>　{esc(str(rule))}</p>{first}<p>终审 {row[0]}　{shot(row[2])}　{esc(row[1])}</p><hr>')
        obj=''.join(f'<p>{r[0]}　{esc(t)}</p><p>{esc(r[1])}</p>' for t,r in zip(d['objectiveTerms'],d['objective']))
        return d['score'],f"""<section><h3>{link(Path(page['path']),label)}　{d['score']:.2%}</h3>
        视觉 {d['visual']:.2%} · {len(d['shots'])} 图 · {link(result,'判分记录')}
        {''.join(tips)}<details><summary>扣分与驳回</summary>{''.join(groups) or '无提案'}</details>
        <details><summary>八类必答与题面视觉项</summary>{''.join(answers)}</details>
        <details><summary>客观项与判分理由</summary>{obj}</details></section>"""
    blocks=[]
    def title(q,k):
        return f'<details><summary>题面和生成规则</summary>{esc(pages[k]["query"])}　{link(OUT/"rules"/(q+".json"),"完整规则")}</details>'
    for k,o in old.items():
        notes=[s[1:] for s,_ in rows.get(k,[])]
        left=panel(k,'全流程',notes)[1]
        right=panel(k,'固定旧证据',notes,True)[1]
        blocks.append(f'<article><h2>{o["name"]} · 历史 {o["hits"][-1]}</h2>{title(k,k)}<div>{left}{right}</div></article>')
    for q,a,b,notes in cohort():
        x,left=panel(a,'人工通过',[])
        y,right=panel(b,'人工未通过',notes)
        order='同向' if x>y else '反向' if x<y else '同分'
        counts[order]+=1
        blocks.append(f'<article><h2>{q} · {order}　{esc(pages[a]["query"][:42])}</h2>{title(q,a)}<div>{left}{right}</div></article>')
    assert counts['原集必答']+counts['扩展必答']==144 and counts['固定必答']==48
    save(OUT/'metrics.json',dict(counts=counts,fresh=fresh,fixed=fixed))
    print(counts)
    head="""<!doctype html><html lang="zh"><meta charset=utf-8><meta name="viewport" content="width=device-width"><title>八类必答回归</title>
    <style>body{font:16px/1.65 system-ui;color:#193650;background:#edf3f5;max-width:1220px;margin:3% auto;padding:0 12px}
    article,header{padding:20px;margin:18px 0;background:white;border-radius:15px}div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(420px,100%),1fr));gap:14px}
    section{background:#f5f8fa;padding:15px;border-radius:10px;overflow-wrap:anywhere}a,b{color:#006d67}summary{cursor:pointer;color:#174ca1}details{margin:10px 0}h2,h3{margin:0}hr{border:1px solid #dae4ec}</style>
    <header><h1>K 线评测 · 八类必答回归</h1>"""
    stats='　／　'.join(f"{k} {counts[k+'命中']}/{counts[k+'问题']}" for k in ['原集','固定','扩展'])
    (OUT/'index.html').write_text(head+f"""<h2>{stats}</h2><p>以最终保留扣分的描述匹配人工具体问题。原集与固定对照为同一批，均含白云机场一处存疑匹配。固定对照沿用原客观分与截图。扩展集按人工原反馈计，泰禾股份仅确认低点。</p>
    <p>全流程 18 份，共 144 项必答。扩展集排序同向 {counts['同向']}/6。盲审按扣分组统计，成立 {counts['成立']}，边界 {counts['边界']}，建议撤销 {counts['建议撤销']}。未改动原分。</p></header>"""+''.join(blocks)+'</html>')

if __name__=='__main__':render()
