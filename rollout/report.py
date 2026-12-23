"""Render a checked result with its frozen criteria, evidence and attempted paths."""
import argparse,json
from html import escape as esc
from pathlib import Path
from .check import check


def build(case,workspace):
    stats=check(case,workspace)
    criteria=json.loads((case/'criteria.json').read_text())
    result=json.loads((workspace/'result.json').read_text())
    html=['''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Rollcraft · 交付验收</title>
<style>body{max-width:1180px;margin:auto;padding:32px 18px;color:#153147;background:#f5f8fb;font:15px/1.7 system-ui}section,details{background:white;border:1px solid #dce5ef;border-radius:12px;padding:18px;margin:14px 0}b,a{color:#00796b}summary{cursor:pointer;font-weight:600}table{width:100%;border-collapse:collapse}td,th{border-bottom:1px solid #deebef;padding:12px 8px;text-align:left;vertical-align:top}th{color:#647789}td:nth-child(2){min-width:150px}small{color:#5b7083}tr.minus{background:#fff2dc}img{max-width:100%}</style>
<small>金融 RL　/　Rollcraft　/　Pi　/　单份调试</small><h1>交付验收 · V1 固定判据</h1>''']
    html.append(f'<section>{esc(criteria["query"])}<h2>得分 {stats["score"]:.2%}　·　{stats["count"]} 项　·　{stats["paths"]} 条操作记录</h2><small>等权平均　｜　低信心 {stats["low"]} 项　｜　橙色为扣分项　｜　记录数由评审提交，不等于覆盖率</small></section>')
    html.append('<details><summary>操作入口与前后状态</summary><table><tr><th>入口</th><th>动作</th><th>操作前</th><th>操作后</th></tr>')
    for row in result['paths']:
        html.append('<tr>'+''.join('<td>'+esc(str(row[k]))+'</td>' for k in ('entry','action','before','after'))+'</tr>')
    html.append('</table></details><section><table><tr><th>编号</th><th>评分要求</th><th>分数</th><th>判定依据与截图</th></tr>')
    for row in sorted(result['rows'],key=lambda x:x['id']):
        i=criteria['items'][row['id']-1]
        style='minus' if row['score']<1 else ''
        html.append(f"""<tr class="{style}"><td>{row['id']}<br>{esc(row['dimension'])}</td><td>{esc(i['statement'])}</td><td><b>{row['score']}</b><br><small>{esc(row['confidence'])}</small></td><td>{esc(row['why'])}""")
        if i['visual']:
            shot=(workspace/row['shot'].removeprefix('/app/')).resolve().relative_to(workspace.resolve())
            from urllib.parse import quote
            url=quote(shot.as_posix())
            html.append(f'<details><summary>查看截图</summary><a href="{url}"><img loading="lazy" src="{url}"></a></details>')
        html.append('</td></tr>')
    (workspace/'report.html').write_text(''.join(html)+'</table></section></html>')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('case',type=Path)
    p.add_argument('workspace',type=Path)
    a=p.parse_args()
    build(a.case,a.workspace)
