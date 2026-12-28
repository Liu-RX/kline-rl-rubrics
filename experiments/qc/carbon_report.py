"""Post-inference only. Preserve the original Flash and Neon annotations."""
import csv
from html import escape
from statistics import median
from .judge import D, MODELS, read

def render():
    root = D/'high'/MODELS[0]
    mapping = read(root/'matches.json')
    arms = [('Flash', D/'v2'/MODELS[-1], 'F'), ('Neon High', D/'high'/MODELS[2], 'N'),
            ('Carbon High', root, 'C')]
    def load(folder,k):
        src=folder/(k+'.json')
        if folder==root and not src.exists():
            src=D/'high_65536'/MODELS[0]/src.name
        return read(src)
    lines = {k:items for k,*items in map(str.split, (D/'issues.txt').read_text().splitlines())}
    rows = []
    page = []
    keys = sorted(mapping)
    for name,folder,tag in arms:
        data = [load(folder,k) for k in keys]
        assert all(d['model']==folder.name for d in data)
        costs = [d['usage']['completion_tokens'] for d in data if d.get('usage')]
        print(name, 'calls',len(data),'findings',sum(len(d['findings']) for d in data),
              'controls',sum(len(d['findings']) for k,d in zip(keys,data) if not lines.get(k)),
              'mean tokens',sum(costs)/len(costs) if costs else None,'median seconds',median(d['seconds'] for d in data),
              'reasoning',sum(d.get('usage',{}).get('completion_tokens_details',{}).get('reasoning_tokens',0) for d in data) if costs else None)
    for k in keys:
        docs = {tag:load(folder,k)['findings'] for name,folder,tag in arms}
        assert len(mapping[k])==len(lines.get(k,[]))
        page.append(f'<h2>{escape(k)}</h2>')
        for item,no in zip(lines.get(k,[]),mapping[k]):
            title,_,labels = item.partition(':')
            row = [k,title[1:]]
            for name,folder,tag in arms:
                ids = [x for x in labels.split(',') if x.startswith(tag)]
                if tag=='C' and no:ids=[f'C{no}']
                assert all(0<int(x[1:])<=len(docs[tag]) for x in ids)
                row.append(' '.join(ids))
            rows.append(row)
            page.append('<p>'+escape(row[1])+'　'+'　'.join(escape(x or '—') for x in row[2:])+'</p>')
        for name,folder,tag in arms:
            page.append(f'<details><summary>{name} · {len(docs[tag])} 条候选</summary>')
            for i,v in enumerate(docs[tag],1):
                shot=escape(str(v['shot']))
                page.append(f'<p><b>{tag}{i}</b> {shot}　'+escape(v['why'])+'</p>')
            page.append('</details>')
        for s in read(D/'shots'/k/'log.json')['shots']:
            assert s.isidentifier() and (D/'shots'/k/(s+'.jpg')).is_file()
            page.append(f'<a href="../../shots/{k}/{s}.jpg">{s}</a>　')
    scores='　'.join(f'{name} {sum(bool(r[j]) for r in rows)}/{len(rows)}' for j,(name,_,_) in enumerate(arms,2))
    print(scores)
    with (root/'comparison.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['编号','人工问题']+[a[0] for a in arms])
        writer.writerows(rows)
    (root/'index.html').write_text("""<!doctype html><meta charset=utf-8><title>Carbon High 对照</title>
    <style>body{max-width:980px;margin:40px auto;padding:0 4%;font:16px/1.6 system-ui;color:#17304a}
    h2{border-top:1px solid #ccd;padding-top:12px}summary,a,b{color:#00756d;cursor:pointer}details{padding:6px}</style>
    <h1>固定截图 · 缺陷候选对照</h1><h3>"""+scores+"""</h3>
    <p>8 份问题页，2 份通过对照。按 F、N、C 顺序显示三组候选编号，— 表示漏检。含偏好提示，不代表实际扣分。两组历史结果沿用原匹配。Carbon 的 n07 在 32,768 上限三次无有效输出，单独补测上限 65,536。<a href="comparison.csv">下载明细</a></p>"""+''.join(page))

if __name__=='__main__':render()
