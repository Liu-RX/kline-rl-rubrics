"""Post-hoc human matching and independent audit. Never imported by the judge."""
from .restore_run import DEST,HOME,api,read,save
from .crossover_report import cohort
from html import escape
from urllib.parse import quote
from pathlib import Path
from collections import Counter
import os

def link(path,label):
    assert path.is_file(),path
    return f'<a target="_blank" rel="noopener noreferrer" href="{quote(os.path.relpath(path,DEST))}">{escape(label)}</a>'

def render():
    review=read(Path(__file__).with_name('restore_audit.json'))
    pages=read(HOME/'manifest.json')
    totals=Counter()
    def panel(mode,k,label):
        root=DEST/mode
        d=read(root/'results'/(k+'.json'))
        folder=root/'supplement'/k
        first=read(folder/'expanded.json')
        rows=first['rows'][:len(d['rules'])]
        out=[]
        for prefix,items in [('R',list(zip(d['rules'],rows))),('P',[(x['hint']['kind'],x['row']) for x in d['checks']])]:
            for i,(name,r) in enumerate(items,1):
                code=prefix+str(i)
                shot=link(next(folder.glob(f'E{r[2]}.*')),f'E{r[2]}')
                audit=''
                if mode=='new' and prefix=='R':
                    for j,other in enumerate(rows[i-1][1].split('E')[1:]):
                        ref=other.split('（')[0].split(' ')[0]
                        if ref.isdigit() and int(ref)!=r[2] and (pic:=next(folder.glob('E'+ref+'.*'),None)):
                            shot+=' '+link(pic,'E'+ref)
                if r[0]<1 and mode=='new':
                    kind,note=review['audit'][k][code]
                    totals[kind]+=1
                    audit=f'<p class="audit">{kind}　{escape(note)}</p>'
                out.append(f'<details {"open" if r[0]<1 else ""}><summary>{code}　{name}　{r[0]}　{shot}</summary>{escape(r[1])}{audit}</details>')
        page=api.jobs[k][1] if mode=='old' else Path(pages[k]['path'])
        obj=''.join(f'<p>客观 R{i}　{escape(r[1])}</p>' for i,r in enumerate(d['objective'],1) if r[0]<1)
        return d,f'<section><h3>{link(page,label)}　{d["score"]:.2%}</h3>视觉 {d["visual"]:.2%} · {len(rows)} 项 · {len(d["checks"])} 个位置 · {len(d["shots"])} 图　{link(root/"results"/(k+".json"),"原始结果")}{obj}{"".join(out)}</section>'
    blocks=[]
    for q,a,b,notes in cohort():
        x,left=panel('new',a,'人工通过')
        y,right=panel('new',b,'人工未通过')
        totals['同向' if x['score']>y['score'] else '反向' if x['score']<y['score'] else '同分']+=1
        totals['通过页扣分']+=int(x['visual']<1)
        totals['人工反馈']+=len(notes)
        totals['命中']+=len(review['matches'].get(b,[]))
        blocks.append(f'<article><h2>{q}　{escape((HOME/"queries"/(q+".txt")).read_text())}</h2><p>人工记录　{escape(" / ".join(notes))}</p><p class="audit">{escape(review["notes"][q])}</p><div>{left}{right}</div></article>')
    old=[]
    for k,s in read(Path(__file__).with_name('six_review.json')).items():
        d,p=panel('old',k,s['name'])
        old.append(f'<article><h2>{s["name"]}　历史 {s["hits"][2]}　恢复 {review["old"][k]}</h2>{p}</article>')
    totals['独立位置']=totals['成立']+totals['误报']+totals['争议']
    save(DEST/'metrics.json',totals)
    print(totals)
    head="""<!doctype html><meta charset=utf-8><title>视觉裁决恢复回归</title>
    <style>body{font:16px/1.65 system-ui;color:#193650;background:#eef4f6;max-width:1270px;margin:3% auto;padding:0 12px}
    article,header{background:white;padding:22px;margin:20px 0;border-radius:15px}h2{font-size:17px}a,summary{color:#00655f}
    details{border-top:1px solid #ddd;padding:6px}summary{cursor:pointer}.audit{color:#854526;background:#fff6eb;padding:7px}
    div{display:grid;grid-template-columns:1fr 1fr;gap:22px}section{min-width:0;overflow-wrap:anywhere}
    @media(max-width:780px){div{display:block}}</style><header><h1>视觉裁决恢复 · 同题回归</h1><p>人工具体召回 1/7。按页面、状态和位置去重，13 条中 3 条明确误报，2 条因浮窗提供等效读数存在争议。旧集回归 9/17，历史最佳 10/17。</p>
    <a href="#old">旧集 9/17</a>　<a href="../index.html">合版对照</a>
    <p>新集按原始人工备注匹配对象和现象。R 为通用及题面检查，P 为逐位置核验，右侧 E 打开截图。分数应用复核前的实际判分，客观项沿用 B。通过页被扣分不等于误报。橙色复核文字仅用于离线统计。</p>"""
    (DEST/'index.html').write_text(head+'　'.join(f'{k} {v}' for k,v in totals.items())+'</header>'+''.join(blocks)+'<h1 id="old">原 6 份 · 冻结证据回归</h1>'+''.join(old))

if __name__=='__main__':render()
