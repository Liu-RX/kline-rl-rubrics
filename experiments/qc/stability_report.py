"""Local stability and severity dashboard. Human pass/fail experiment is separate."""
from .stability import analyze,HOME,DEST,read,RUNS,trial,KEYS,pstdev,mean
from .six_report import STYLE
from .paired_capture import page
from html import escape
from itertools import combinations
import os

def link(path,label):
    assert path.is_file(),path
    return f'<a href="{escape(os.path.relpath(path,DEST))}" target="_blank" rel="noopener">{escape(label)}</a>'

def run():
    data=analyze()
    penalty=read(DEST/'penalties.json')
    sev={**read(HOME/'severity1.json'),**read(HOME/'severity2.json')}
    rows={k:[trial(k,r) for r in RUNS] for k in KEYS}
    out=[f'''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>三轮稳定性与严重缺陷</title><style>{STYLE}td,th{{white-space:nowrap}}article{{margin:15px 0}}a{{margin-right:8px}}section{{padding:18px}}summary{{padding:10px}}</style>
    <h1>三轮稳定性与严重缺陷</h1>6 题 × 4 份交付 × 3 轮。客观分、规则、截图和提示固定。参考 {link(HOME/'index.html','首轮看板')}。
    <h2>同题排序与分数波动</h2>每份取三轮总体标准差，再对 24 份求均值。36 个同题对各比较三种轮次组合。翻转率分母仅含两轮都有严格顺序的比较。
    <aside><table><tr><th>阶段</th><th>分数</th><th>平均标准差</th><th>平均同题差</th><th>三次相同</th><th>翻转</th><th>一轮平局</th><th>均平局</th></tr>''']
    for mode,title in [('enhanced','初判'),('reviewed','复核')]:
        for f,name in [('score','综合'),('visual','视觉')]:
            s=data[mode][f]
            out.append(f'<tr><td>{title}</td><td>{name}</td><td>{100*s["std"]:.2f} 分</td><td>{100*s["gap"]:.2f} 分</td><td>{s["perfect"]}/24</td><td>{s["flips"]}/{s["distinct"]}</td><td>{s["tied"]}</td><td>{s["both"]}</td></tr>')
    out.append('</table></aside><h2>具体问题复现</h2>按触发状态、受损对象和机制合并同义描述，匹配模型看不到分数、判分阶段和轮次。三轮并集中的问题只计一次。')
    for m,title in [('enhanced','初判'),('reviewed','复核')]:
        s=data[m]['issues']
        out.append(f'<p>{title}　只出现一次 {s["once"]}　两次 {s["twice"]}　三次 {s["always"]}　两轮交并比（合并统计）{s["pair_jaccard"]:.1%}</p>')
    out.append('<h2>按起始综合分差检查下一次结果</h2>探索性切分。每轮分别作为起点，比较另两轮，排除起始并列。双向统计包含重复观测，不是独立样本。')
    for mode,title in [('enhanced','初判'),('reviewed','复核')]:
        for band,label in [('small','不超过 2 个百分点'),('large','超过 2 个百分点')]:
            m=data[mode]['margin'][band]
            out.append(f'<p>{title}　{label}　同向 {m["same"]}　翻转 {m["flip"]}　打平 {m["tie"]}</p>')
    out.append('<h2>严重缺陷模拟</h2>按一次独立审核固定等级。2 级视觉上限为零或综合分减 10 分，1 级视觉上限为 50% 或综合分减 4 分。两方案分开计算。下列均为三轮综合分均值。')
    for k,(level,why,img) in sev.items():
        if not level:continue
        vals=[mean(p[a] for p in penalty[k]) for a in ['original','visual_cap','deduction']]
        out.append(f'<article>{link(HOME/"geometry"/k/img,k)} {level} 级　原 {vals[0]:.2%}　视觉封顶 {vals[1]:.2%}　固定扣分 {vals[2]:.2%}<p>{escape(why)}</p></article>')
    out.append('<h2>复核后有过反向排序的同题对</h2>下表为左侧交付减右侧交付的分差，按百分点计。')
    for a,b in combinations(KEYS,2):
        if a.split('__')[0]!=b.split('__')[0]:continue
        for f,name in [('score','综合'),('visual','视觉')]:
            diffs=[round(100*(x['reviewed'][f]-y['reviewed'][f]),2) for x,y in zip(rows[a],rows[b])]
            if min(diffs)<0<max(diffs):out.append(f'<p>{name}　<a href="#{a}">{a}</a> / <a href="#{b}">{b[-3:]}</a>　{diffs}</p>')
    out.append('<h2>逐份交付</h2>展开查看三轮综合分、视觉分和复核缺陷证据。')
    for k,rs in rows.items():
        std=pstdev(r['reviewed']['score'] for r in rs)
        out.append(f'<details id="{k}"><summary>{k}　复核综合分标准差 {std*100:.2f} 分</summary><article>{link(page(k),"打开原产物")}　{escape(sev[k][1])}')
        for i,r in enumerate(rs,1):
            out.append(f'<h4>第 {i} 轮　综合 {r["enhanced"]["score"]:.2%} → {r["reviewed"]["score"]:.2%}　视觉 {r["enhanced"]["visual"]:.1%} → {r["reviewed"]["visual"]:.1%}</h4>')
            for g in r['reviewed']['issues']:
                name=r['frames'][g['ref']]
                out.append(f'<p>{link(HOME/"geometry"/k/(name+".jpg"),name)}R{g["rule"]} · {g["value"]}　{escape(g["why"])}</p>')
        out.append('</article></details>')
    (DEST/'index.html').write_text(''.join(out))
if __name__=='__main__':run()
