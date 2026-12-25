"""Render locally reviewed runs. This module is never imported by a judge."""
from . import sprint_report as board
from .aggregation import scores
from .full_specs import OUT,read
from html import escape
from pathlib import Path
import json,sys

DEST=OUT/'sprint-flash'
MODES={'probes':'原检测','extended':'联合复判','supplement':'单独补判'}
STYLE="""body{font:15px/1.65 system-ui;color:#172e44;background:#f1f5f8;margin:3%}
section,article,table{background:white;padding:16px;border-radius:12px}section{margin:30px 0}
table{width:100%;text-align:left;border-collapse:collapse}td,th{padding:10px;border-bottom:1px solid #dce6ec}
a{color:#036a82}summary{cursor:pointer}details{border-top:1px solid #dae2eb;padding:9px 0;overflow-wrap:anywhere}
.s0{color:#ab3d11}div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(340px,100%),1fr));gap:10px}
article{background:#f6f9fb}strong{font-size:24px}p{color:#445b70}aside{overflow:auto}"""

def render(audit):
    board.DEST=DEST
    top=[];body=[];table=[]
    for key,item in audit.items():
        name=escape(item['name'])
        q=escape(read(OUT/'rules'/f'{key}.json')['query'])
        title=f'<a href="#{key}">{name}</a>'
        top.append('<tr><td>'+escape(item['group'])+'</td><td>'+title+'</td>'+''.join(f'<td>{escape(v)}</td>' for v in item['hits'])+'</tr>')
        body.append(f'<section id="{key}"><h2>{name}　{board.link(board.jobs[key][1],"打开产物")}</h2><p>{q}</p>人工复核　{escape(item["note"])}<div>')
        for mode,label in MODES.items():
            d=read(DEST/mode/(key+'.json'))
            if mode=='probes':base=d
            assert d['objective']==base['objective'] and d['visualWeight']==base['visualWeight']
            table.append(f'<tr class="{mode}"><td>{title}</td><td>{label}</td>'+''.join(f'<td>{s:.2%}</td>' for s in scores(d).values())+'</tr>')
            body.append(board.panel(label,d,DEST/mode/key))
        body.append('</div><a href="#top">返回对照表</a></section>')
    page=f'''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>视觉检测与奖励聚合</title>
<style>{STYLE}</style><h1 id="top">视觉检测与奖励聚合 · 六份交付</h1>
Flash 复判视觉项，沿用历史 Neon 客观分。新增组单独核对，通过对照列出视觉扣分。<h2>人工问题命中</h2>
<aside><table><tr><th>分组</th><th>产物</th><th>原检测</th><th>联合复判</th><th>单独补判</th></tr>{''.join(top)}</table></aside>
<h2>固定判分，切换评分实验</h2>
<select onchange="show(this.value)">{''.join(f'<option value="{m}">{v}</option>' for m,v in MODES.items())}</select>
<p>最低分按每个视觉项最严重的扣分计算。累计按候选类型去重，封顶方案对额外损失减半，每项最多额外扣 0.5。视觉总权重不变。分数跨题不可视为同题排序。</p>
<aside><table><tr><th>产物</th><th>检测方式</th><th>最低分</th><th>累计</th><th>分级封顶</th></tr>{''.join(table)}</table></aside>
<script>function show(m){{document.querySelectorAll('tr[class]').forEach(r=>r.hidden=r.className!==m)}}show('probes')</script>
<h2>逐项判分与证据</h2>各列使用最低分合并。点击 E 编号打开原始截图。{''.join(body)}'''
    (DEST/'six.html').write_text(page)

if __name__=='__main__':
    render(json.loads(Path(sys.argv[1]).read_text()))
