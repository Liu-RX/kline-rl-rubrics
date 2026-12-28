"""Read-only join of independent blind reviews, historic judgments and local replays."""
from .paired_capture import HOME,delivery_root,V1,KEYS,PILOT,EXPAND,page,read,save
from .root_review import aggregate
from .six_report import STYLE
from itertools import combinations
from html import escape as e
import os

ARMS={'v1':'V1','enhanced':'增强','minimum':'复核最低分','additive':'复核累计','capped':'复核封顶'}

def pack(k):
    q=k.split('__')[0]
    v=read(V1/'standalone'/f'{k}.json')
    b=read(HOME/'enhanced'/f'{k}.json')
    review=read(HOME/'review'/f'{k}.json')
    roots=read(HOME/'roots'/f'{k}.json')['groups']
    n=len(b['rows'])
    assert v['rows'][:-n]==b['objective'] and v['terms'][-n:]==list(b['rules'].values())
    scores=aggregate(n,roots,b['objective'])
    scores.update(v1=dict(score=v['score'],visual=sum(r[0] for r in v['rows'][-n:])/n),
                  enhanced=dict(score=b['score'],visual=b['visual']))
    return dict(key=k,query=q,scores=scores,review=review,roots=roots,v=v,b=b)

def metrics(rows):
    result={}
    for arm in ARMS:
        gaps=[]; matches=loss=ties=blindties=0
        for a,b in combinations(rows,2):
            if a['query']!=b['query']:continue
            x,y=a['scores'][arm],b['scores'][arm]
            gaps.append(abs(x['score']-y['score']))
            criterion=a['blind'][0]-b['blind'][0]
            pred=round(x['visual']-y['visual'],9)
            if not criterion:blindties+=1
            elif not pred:ties+=1
            elif criterion*pred>0:matches+=1
            else:loss+=1
        result[arm]=dict(pairs=len(gaps),different=sum(g>1e-8 for g in gaps),gap=sum(gaps)/len(gaps),
                         matches=matches,loss=loss,ties=ties,blindties=blindties)
    return result

def link(path,label):
    assert path.is_file(),path
    return f'<a target="_blank" rel="noopener" href="{e(os.path.relpath(path,HOME))}">{e(label)}</a>'

def evidence(row):
    k,b,v=row['key'],row['b'],row['v']
    n=len(b['rows'])
    def shot(ref):
        s=next(s for s in b['shots'] if s['id']==ref)
        return link(HOME/'geometry'/k/(s['action']['shot']+'.jpg'),f"E{ref} {s['action']['shot']}")
    parts=[f'<details><summary>{k.split("__")[1]}　盲评 {row["blind"][0]}/4　{e(row["blind"][1])}</summary>',
           link(page(k),'打开交付')+'　'+'　'.join(shot(s['id']) for s in b['shots'])]
    parts.append('<h4>最终缺陷与证据</h4>')
    for g in row['roots']:
        parts.append(f'<p>R{g["rule"]} · {g["value"]}　'+ ' '.join(shot(i) for i in g['refs'])+'　'+e(g['why'])+'</p>')
    if not row['roots']:parts.append('无视觉扣分')
    parts.append('<h4>初判对照</h4>')
    for i,(rule,old,new) in enumerate(zip(v['terms'][-n:],v['rows'][-n:],b['rows']),1):
        parts.append(f'<p>R{i} {e(rule)}<br>V1 · {old[0]}　{e(old[1])}<br>增强 · {new[0]}　{shot(new[2])}　{e(new[1])}</p>')
    parts.append('<h4>复核轨迹</h4>')
    for i,p in row['review']['proposals'].items():
        parts.append(f'<p>#{i} R{p["rule"]}　{shot(p["ref"])}　{e(p["why"])}</p>')
    for g in row['review']['groups']:
        parts.append(f'<p>提案 {g["ids"]} → R{g["rule"]} · {g["value"]}　{e(g["why"])}</p>')
    parts.append('<details><summary>冻结的客观规则和分数</summary>')
    for name,r in zip(v['terms'],b['objective']):parts.append(f'<p>{r[0]}　{e(name)}　{e(r[1])}</p>')
    return ''.join(parts)+'</details></details>'

def audit():
    parts=['<h2>人工标注回归 · 另六份交付</h2><p>上轮补判后的原始缺陷提案经过截图复核，再合并同类重复。人工明确命中仍为 10/17，两份通过页中一份有视觉扣分。点击查看证据。</p>']
    labels=read(ROOT_FILE)
    for key,meta in labels.items():
        review=read(HOME/'review'/(key+'.json'))
        groups=read(HOME/'roots'/(key+'.json'))['groups']
        folder=HOME.parent/'full/sprint-flash/supplement'/key
        parts.append(f'<details><summary>{e(meta["name"])}　{len(review["proposals"])} 条提案 → {len(groups)} 组　上轮命中 {e(meta["hits"][-1])}</summary>')
        for g in groups:
            refs='　'.join(link(next(folder.glob(f'E{i}.*')),f'E{i}') for i in g['refs'])
            parts.append(f'<p>{refs}　分项得分 {g["value"]}　{e(g["why"])}</p>')
        parts.append('</details>')
    return ''.join(parts)

from pathlib import Path
ROOT_FILE=Path(__file__).with_name('six_review.json')

def run():
    blind={**read(HOME/'blind1.json'),**read(HOME/'blind2.json')}
    rows=[dict(pack(k),blind=blind[k]) for k in KEYS]
    report=['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>同题交付比较</title><style>'+STYLE+'th{white-space:nowrap}details{padding:14px}section{scroll-margin:16px}</style>',
            '<h1>同题交付比较 · 6 题 × 4 份</h1>每题共享 V1 规则，冻结客观分。盲评来自两位独立模型评审，各负责三题，只用于比较视觉顺序。总分差距描述区分度，不代表准确率。']
    stats={}
    for title,queries in [('全部',PILOT+EXPAND),('先导',PILOT),('扩展',EXPAND)]:
        subset=[r for r in rows if r['query'] in queries]
        stats[title]=m=metrics(subset)
        report.append(f'<h2>{title}</h2><aside><table><tr><th>版本</th><th>总分异分对</th><th>平均总分差</th><th>视觉同向</th><th>反向</th><th>模型打平</th><th>盲评并列（排除）</th></tr>')
        for arm,s in m.items():
            report.append(f'<tr><td>{ARMS[arm]}</td><td>{s["different"]}/{s["pairs"]}</td><td>{s["gap"]:.2%}</td><td>{s["matches"]}</td><td>{s["loss"]}</td><td>{s["ties"]}</td><td>{s["blindties"]}</td></tr>')
        report.append('</table></aside>')
    for q in PILOT+EXPAND:
        group=[r for r in rows if r['query']==q]
        report.append(f'<section><h2>{q}</h2><p>{e((delivery_root()/"queries"/(q+".txt")).read_text())}</p>各列为综合分 / 视觉分。点击下方副本查看分项、截图和复核记录。<aside><table><tr><th>副本</th><th>盲评</th>'+''.join(f'<th>{a}</th>' for a in ARMS.values())+'</tr>')
        for r in group:
            report.append(f'<tr><td>{link(page(r["key"]),r["key"].split("__")[1])}</td><td>{r["blind"][0]}/4</td>'+''.join(f'<td>{r["scores"][a]["score"]:.2%} / {r["scores"][a]["visual"]:.1%}</td>' for a in ARMS)+'</tr>')
        report.append('</table></aside>'+''.join(evidence(r) for r in group)+'</section>')
    report.append(audit())
    save(HOME/'metrics.json',stats)
    (HOME/'index.html').write_text(''.join(report))
    print(stats)

if __name__=='__main__':run()
