"""Local pre/post regression report. Reference labels join only here."""
from .formal_batch import DEST, OUT, read
from pathlib import Path
from statistics import mean
from html import escape
from urllib.parse import quote
import os

def link(file,text):
    assert Path(file).is_file(),file
    return f'<a href="{quote(os.path.relpath(file,DEST))}" target="_blank" rel="noopener">{escape(text)}</a>'

def card(p,k,d,scores,src,folder,refs=()):
    fs=d['confirmed']
    tag=' '.join(sorted(set(f['level'] for f in fs)))
    rows=''
    for a in d.get('reversals',[]):
        rows+=f"<p>复核撤销 R{a['rubric']}　{escape(a['why'])}</p>"
    for f in fs:
        rows+=f"""<p><b>{f['level']}　R{f['rubric']}　{f['before']} → {f['after']}</b>　{escape(f['why'])}</p>"""
    for f in d['advisory']:
        rows+='<p class="muted">仅留证 · '+escape(f['why']+' · '+f['reason'])+'</p>'
    for i in refs:
        if not i['paid'] and not any(f['code']==i['code'] for f in fs):
            rows+='<p class="miss">仍未扣到 · '+escape(i['why'])+'</p>'
            tag+=' missed'
    details=''
    terms=d['objectiveTerms']+list(d['rules'].values())
    for i,(term,row) in enumerate(zip(terms,d['objective']+d['rows']),1):
        details+=f"<p><b>R{i} · {row[0]} / 1 · {d['levels'].get(str(i),'通过')}</b> {escape(term)}<br>{escape(row[1])}</p>"
    links=[link(p['path'],'打开产物'),link(src,'正式结果与计算底稿')]
    for name in ('peak.jpg','brush.jpg','emptyZoom.jpg','stationary.jpg','refreshed.jpg','controls_01.jpg','consistency.json'):
        if (folder/name).exists():links.append(link(folder/name,name.split('.')[0]))
    return f"""<article id="{k}" data-c="{tag}"><strong>{' → '.join(f'{v*100:.2f}' for v in scores)}</strong>
    <small>{k}　最高等级 {d['severity']}</small><h3>{escape(p['query'])}</h3>
    {rows or '无新增判罚'}<footer>{'　'.join(links)}</footer><details><summary>全部 rubric 与得分</summary>{details}</details></article>"""

def report():
    targets=read(Path(__file__).with_name('blind50_refs.json'))['targets']
    pages=read(OUT/'pages.json')
    cards=[]
    allscores=[]
    hits=[0,0,0]
    for k,p in pages.items():
        f=OUT/'integrated'/k/'scored.json'
        d=read(f)
        first=read(OUT/'formal1'/k/'scored.json')
        scores=[d['preReview']['score'],first['score'],d['score']]
        refs=[]
        for key,code,level,why,paid in targets:
            if key!=k:continue
            if code=='math':
                # The historical table used a category instead of metric identifiers.
                code=next(metric for phrase,metric in [('MA20','ma20'),('最大回撤','drawdown'),('放量','volume_direction'),('GC001','repo_days'),('逆回购','repo_days')] if phrase in why)
            refs.append(dict(code=code,why=why,paid=paid))
            for i,r in enumerate([None,first,d]):
                if paid or (r and any(a['code']==code for a in r['confirmed'])):hits[i]+=1
        allscores.append((bool(refs),scores))
        cards.append((not bool(refs),d['severity'] if d['severity']!='OK' else 'Z',-scores[-1],card(p,k,d,scores,f,OUT/('formal3' if (OUT/'formal3'/k/'result.json').exists() else 'formal2')/k,refs)))
    stats=''
    for name,group in [('全部',None),('确认有严重问题',True),('其余',False)]:
        nums=[s for flag,s in allscores if group is None or flag==group]
        stats+=f'<tr><td>{name} · {len(nums)} 份</td>'+''.join(f'<td>{mean(v)*100:.2f}</td>' for v in zip(*nums))+'</tr>'
    stats+='<tr><td>具体问题命中</td>'+''.join(f'<td>{n} / {len(targets)}</td>' for n in hits)+'</tr>'
    fresh=[]
    for k,p in read(DEST/'pages.json').items():
        src=DEST/'final/results'/(k+'.json')
        d=read(src)
        assert not d['impact'].get('error')
        fresh.append(card(p,'fresh-'+k,d,[d['preReview']['score'],d['score']],src,DEST/'final/impact'/k))
    html=HEAD+stats+'</table><nav><button onclick="pick(0)">50 份固定回放</button><button onclick="pick(1)">11 份重新评测</button>　<select onchange="filterRows()"><option value="">全部</option><option>S0</option><option>S1</option><option>S2</option><option value="missed">仍有漏扣</option></select> <input oninput="filterRows()" placeholder="搜索股票、编号或原因"> <span></span></nav>'
    html+='<section>原分 → 接入专项 → 再接入复算与反证复核。冻结原始模型评分，两个版本分别重新运行浏览器。'+''.join(x[-1] for x in sorted(cards))+'</section>'
    html+='<section hidden>重新运行模型、浏览器和正式评分。分数为本次模型初判 → 合并取证后的正式分。同一条已扣到零分时不重复扣分。'+''.join(fresh)+'</section>'
    (DEST/'index.html').write_text(html+SCRIPT)
    print(hits,len(fresh))

HEAD="""<!doctype html><meta charset=utf-8><title>正式质检 · 双阶段回归</title>
<style>body{font:15px/1.65 system-ui;color:#18334b;background:#f1f5f7;margin:30px auto;width:92%;max-width:1100px}
article,table,nav{background:white;border-radius:12px;margin:14px 0;padding:18px}nav{position:sticky;top:0;border-bottom:2px solid teal}
strong{float:right;font-size:22px;color:teal;margin-left:18px}small,.muted{color:#6b7b8d}button,input,select{font:inherit;padding:6px;margin:3px;border-radius:6px;border:1px solid #abc;background:#fff}
button,summary{cursor:pointer;color:#075b80}a{color:#075b80}table{width:100%;text-align:left}th,td{padding:5px}
p{padding:8px;background:#f7f9fb}b{color:#925021}.miss{color:#9e3518}details,footer{margin-top:12px}</style>
<h1>正式质检 · 两次接入回归</h1>按原权重计分，未加严重等级总分上限。两组实验有重复产物，不能合并作新盲测。筛选等级针对新增检查，普通扣分按原项分值与理由估级。
<table><tr><th>固定回放</th><th>原评分</th><th>接入专项</th><th>再接入复算</th></tr>"""
SCRIPT="""<script>
let mode=0;function pick(i){mode=i;document.querySelectorAll('section').forEach((s,j)=>s.hidden=i!==j);filterRows()}
function filterRows(){let n=0;for(const a of document.querySelectorAll('section')[mode].querySelectorAll('article')){
a.hidden=!a.dataset.c.includes(document.querySelector('select').value)||!a.textContent.includes(document.querySelector('input').value.trim());n+=!a.hidden}
document.querySelector('span').textContent=n+' 份'}
pick(+location.hash.startsWith('#fresh-'))</script>"""
if __name__=='__main__':report()
