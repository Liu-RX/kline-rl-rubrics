"""Offline visual experiment report. Labels are joined only here, after judging."""
from html import escape as esc
import os,sys
from .full_agent import jobs, OUT, read

DEST=OUT/'sprint'
def link(path,label):
    assert path.is_file(),path
    return f'<a target="_blank" rel="noopener" href="{esc(os.path.relpath(path,DEST))}">{esc(label)}</a>'

def panel(title,d,folder):
    parts=[f'<article><h3>{title}</h3><strong>{d["score"]:.1%}</strong> 综合 · 视觉 {d["visual"]:.1%} · {len(d["shots"])} 图']
    for name,(value,reason,ref) in zip(d['rules'].values(),d['rows']):
        path=next(folder.glob(f'E{ref}.*'))
        parts.append(f'<details {"open" if value<1 else ""}><summary class="s{int(value==1)}">{value}　{esc(name.split("。")[0][:26])}</summary>{link(path,f"E{ref}")} {esc(reason)}<p>{esc(name)}</p></details>')
    if d.get('checks'):
        parts.append('<h3>逐条核验 · 已合并计分</h3>')
        for item in d['checks']:
            v,why,ref=item['row']
            parts.append(f'<p>{link(next(folder.glob(f"E{ref}.*")),f"E{ref}")}　{v}　{esc(why)}</p>')
    return ''.join(parts)+'</article>'

def case(k,issues):
    q=read(OUT/'rules'/f'{k}.json')['query']
    old=read(OUT/'neon/results'/f'{k}.json')
    cov=DEST/'coverage'/k
    state=read(cov/'coverage.json')
    out=[f'<section><h2>{esc(k)}　{esc(q[:24])}…　{link(jobs[k][1],"打开产物")}</h2><p>{esc(q)}</p>',
         f'人工记录　{esc(issues)}<p>历史总分 {old["score"]:.1%}　补齐前缺少的取证项　{esc("、".join(state["before"]))}</p>']
    out.append('证据　'+'　'.join(link(next(cov.glob(f'E{ref}.*')),f'{name} E{ref}') for name,ref in state['seen'].items()))
    out.append('<div>')
    modes=[('original','原规则复判'),('split','拆分视觉项'),('coverage','拆分并补图'),('focus','拆分、补图和定位'),('compact','原规则、补图和定位')]
    if geometry:
        modes=[('focus','上轮定位组'),('geometry','增加五类检测'),('probes','过滤并逐项核验')]
    for mode,title in modes:
        d=read(DEST/mode/f'{k}.json')
        assert d['objective']==old['rows'][:len(d['objective'])]
        out.append(panel(title,d,DEST/mode/k if mode not in ('original','split') else cov))
    return ''.join(out)+'</div></section>'

if __name__=='__main__':
    geometry='--geometry' in sys.argv
    if geometry:sys.argv.remove('--geometry')
    flash='--flash' in sys.argv
    if flash:DEST=OUT/'sprint-flash'
    issues={i[0]:'　'.join(x.split(':')[0][1:] for x in i[1:]) for line in (OUT.parent/'issues.txt').read_text().splitlines() if (i:=line.split())}
    page='''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>K 线视觉复判</title>
<style>body{background:#f2f5f9;color:#18283f;margin:4%;font:15px/1.7 system-ui}section{margin:40px 0}div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(340px,100%),1fr));gap:14px;margin-top:18px}article{background:white;padding:20px;border-radius:14px}strong{font-size:26px}a{color:#146588}details{border-top:1px solid #dde5eb;padding:10px 0;overflow-wrap:anywhere}summary{cursor:pointer;font-weight:600}.s0{color:#a73b18}p{color:#53657b}</style>
<h1>K 线视觉复判 · MODEL</h1>五组固定客观分和视觉总权重。原规则复判使用统一的独立视觉提示，历史总分来自原多轮评测。点击分项查看规则与理由，点击 E 编号查看截图。取证项只表示有操作画面。定位组同时给出风险坐标和临时遮挡豁免说明。'''
    page=page.replace("MODEL","Flash（沿用 Neon 客观分和取证记录）" if flash else "Neon")
    if geometry:
        page=page.replace('五组固定','三组固定').replace('原规则复判使用统一的独立视觉提示，','')
    if '--review' in sys.argv:
        sys.argv.remove('--review')
        review=(DEST/('geometry-review.txt' if geometry else 'review.txt')).read_text()
        page+=f'<h2>本轮人工复核</h2><p>{esc(review)}</p>'
    page+=''.join(case(k,issues.get(k,'未记录问题')) for k in sys.argv[1:] if k!='--flash')
    (DEST/('geometry.html' if geometry else 'index.html')).write_text(page)
