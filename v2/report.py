"""Build a static local review page without embedding model traces or credentials."""
import json
from html import escape as h
from pathlib import Path
from .gateway import ROOT


def build(base):
    chunks=['''<!doctype html><meta charset="utf-8"><title>K线评测 V2</title>
    <style>body{max-width:1200px;margin:3rem auto;font:16px/1.6 system-ui;color:#142c42}
    table{border-collapse:collapse;width:100%}td,th{padding:9px;text-align:left;border-bottom:1px solid #ccd}
    th,summary{background:#edf5f7;padding:12px}details{margin:12px 0}summary{cursor:pointer}
    tr.bad{background:#fff0dc}a{color:#07646c}small{color:#47656c}</style>
    <h1>K 线评测 · V2</h1><h2>合成网页实测</h2><p>逐项平均仅供诊断。缺证不出均分，核心项失败另列。</p>''']
    for path in sorted((base/'control/regression').glob('*/decision.json')):
        a=json.loads(path.read_text())
        chunks.append(f"<details open><summary>{h(path.parent.name)} · {a['mean']} · 核心失败 {len(a['failed_gates'])}</summary><table>")
        for i in a['rows']:
            links=' '.join(f'<a href="{path.parent.relative_to(base)}/{n}.png">截图 {n}</a>'
                           for n in i['evidence'] if (path.parent/f'{n}.png').exists())
            css='bad' if i['score']!=1 else ''
            chunks.append(f"<tr class='{css}'><td>{h(i['ref'])}</td><td>{i['score']}</td><td>{h(i['why'])} {links}</td></tr>")
        chunks.append('</table></details>')
    chunks.append('<h2>调试集生成规则</h2><p>历史分为旧版独立评测，仅作对照。新版未对原交付重判。</p>')
    for f in sorted((base/'second').glob('*.json')):
        if f.name.endswith('.review.json'):
            continue
        a=json.loads(f.read_text())
        chunks.append(f"<details><summary>{h(f.stem)} · {len(a['items'])} 项</summary><p>{h(a['query'])}</p>")
        replay=base/'replay2'/f.name
        if replay.exists():
            data=json.loads(replay.read_text())
            if data['version']==a['version']:
                chunks.append('旧版独立分 '+ ' / '.join(f"{r['baseline']:.1%}" for r in data['scores']))
        chunks.append('<table><tr><th>维度</th><th>规则</th><th>判据与取证</th></tr>')
        for i in a['items']:
            label='核心' if i['gate'] else ''
            chunks.append(f"<tr><td>{h(i['dimension'])}</td><td>{h(i['ref'])} {label}</td><td>{h(i['statement'])}<br><small>{h(i['kind'])} · {h(i['observable'])}</small></td></tr>")
        chunks.append('</table></details>')
    (base/'review.html').write_text('\n'.join(chunks))


if __name__=='__main__':
    build(ROOT/'evaluation/v2')
