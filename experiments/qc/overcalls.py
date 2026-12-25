"""Post-hoc sensitivity analysis, keeping scores and screenshots unchanged."""
from .eight_report import OUT,read,cohort,clear,border,link,esc
from pathlib import Path
from statistics import mean
from collections import Counter

examples=[
('09853e155c',1,'光大证券 · 完整日期就在浮窗里','黑色日期标签被盖住了一部分，但白色浮窗顶部完整显示 2026-10-08。按等效读数豁免，撤销后这对产物从同分变为同向。'),
('57b2678bd9',2,'泰禾股份 · 同一日期出现三次','主图、副图和浮窗同步显示 2026-11-13。没有发现相互矛盾的日期，重复显示本身属于样式选择。第 1 组还对日期遮挡扣了分。'),
('0f62eee69b',3,'保利置业 · 悬停挡住了另一天','光标在 06-08，浮窗挡住 06-11 的部分涨跌幅。当前日完整可读。第 2 组窄屏浮层压说明也在同一类别，撤销一组不会加分。'),
('2a176552bd',1,'锦江酒店 · 光标替换同日刻度','拖拽到 11-04 时，浮层完整显示 2026-11-04。两组相似现象按同一类扣一次。人工指出的高低点越界并未命中，所以撤销后原来的同向排序消失。')]
style="""<!doctype html><html lang="zh"><meta charset=utf-8><meta name="viewport" content="width=device-width"><title>误扣复核与新样本回归</title><style>
body{font:16px/1.65 system-ui;max-width:1120px;background:#eff3f5;color:#17304a;margin:32px auto;padding:0 14px}article,header{background:white;padding:22px;border-radius:14px;margin:16px 0}
img{width:100%;display:block;margin-top:16px}a,summary{color:#006958;cursor:pointer}h2,h3{margin:0 0 10px}table{width:100%;font-variant-numeric:tabular-nums;border-collapse:collapse}td,th{text-align:left;padding:8px;border-bottom:1px solid #dae4ea}details{margin:10px 0}blockquote{background:#fff2e4;padding:12px;margin:8px 0}b{color:#a04a11}section{overflow:auto}</style>"""

def rescore(d,ids):
    w=d['visualWeight']
    kept=[g for i,g in enumerate(d['groups'],1) if i in ids]
    v=mean(min([1]+[g['value'] for g in kept if g['rule']==i]) for i in range(1,10))
    return (sum(r[0] for r in d['objective'])+w*v)/(len(d['objective'])+w)

def render():
    data={}
    rows=[]
    counts=Counter()
    audit=[]
    for q,a,b,_ in cohort():
        for k in (a,b):
            d=read(OUT/'final/results'/f'{k}.json')
            ids=clear.get(k,[])+border.get(k,[])
            assert abs(d['score']-rescore(d,range(1,1+len(d['groups']))))<1e-8
            data[k]=(d['score'],rescore(d,ids))
            for i,g in enumerate(d['groups'],1):
                if g['value']==1:continue
                verdict='成立' if i in clear.get(k,[]) else '边界' if i in ids else '建议撤销'
                pic=next((OUT/'visual/supplement'/k).glob('E%d.*'%g['ref']))
                audit.append(f'<p>{q} {"通过" if k==a else "未通过"} #{i}　{link(pic,verdict)}　{esc(g["why"])}</p>')
                counts[verdict]+=1
        def pair(j):
            x,y=data[a][j],data[b][j]
            sign='同向' if x>y else '反向' if x<y else '同分'
            counts[str(j)+sign]+=1
            return f'{x:.2%} / {y:.2%}　{sign}'
        rows.append(f'<tr><td>{q}</td><td>{pair(0)}</td><td>{pair(1)}</td></tr>')
    losses=[100*(b-a) for a,b in data.values() if b>a]
    print(counts,len(losses),mean(losses),max(losses),sum(losses))
    print(rows)
    body=f"""<header><h1>误扣复核 · 6 对产物</h1>独立模型盲审建议撤销 13 / 22 组视觉扣分。保留 3 组边界项，仅移除建议撤销组，按原公式重算。{len(losses)} 份总分会回升，受影响页平均回升 {mean(losses):.2f} 个百分点。<p>每格依次为人工通过页和未通过页。模拟分不写回评测结果。</p>
    <section><table><tr><th>题号</th><th>原始总分</th><th>模拟撤销后</th></tr>{''.join(rows)}</table></section>
    <details><summary>查看 22 组盲审与原始扣分证据</summary>{''.join(audit)}</details></header>"""
    pages=read(OUT/'pages.json')
    for k,i,title,why in examples:
        d=read(OUT/'final/results'/f'{k}.json')
        g=d['groups'][i-1]
        pic=next((OUT/'visual/supplement'/k).glob('E%d.*'%g['ref']))
        a,b=data[k]
        body+=f"""<article><h2>{title}</h2>{link(Path(pages[k]['path']),'交互产物')}　{link(pic,'打开原图')}　此页全部建议撤销组移除后 {a:.2%} → {b:.2%}
        <blockquote>原判 #{i}　{esc(g['why'])}</blockquote>{why}<img src="{pic.relative_to(OUT)}" alt="{title}"></article>"""
    (OUT/'overcalls.html').write_text(style+body+'</html>')

if __name__=='__main__':render()
