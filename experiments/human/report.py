"""Join labels after scoring and display criterion-level evidence."""
from html import escape as e
from urllib.parse import quote
from .sample import D,dims,json,collections
from kline.scoring.atomic import read,save
labels=read(D/'labels.json')
checks=read(D/'final_first.json')+read(D/'final_last.json')
names=dict(zip(dims,'蜡烛与文字 坐标文字 元素遮挡 边缘裁切 交互 蜡烛绘制 内容与坐标 易用性'.split()))
counts=collections.Counter()
rows=[]
assert len(labels)==24
for n,label in enumerate(labels):
    k=f'h{n:02}'
    scores=read(D/'clean'/f'{k}.json')
    log=read(D/'clean-judge/runs'/k/'decision.json')
    assert log['terms']==scores['terms']
    for f in [log,read(D/'clean-judge/runs'/k/'self.json')]:
        for call in f['log']:
            if 'error' not in call['result']:
                assert not any(x in call['call'].get('path','').lower() for x in ['trajectory','screening','provenance','memory/','annotation'])
    issues=[x for x in checks if x['key']==k and x['human']=='fail']
    assert sorted(x['dimension'] for x in issues)==sorted(d for d in dims if 'fail' in label[d]),k
    hits=sum(bool(x['match']) for x in issues)
    loss=sum(r[0]<1 for r in scores['rows'])
    counts['items']+=len(scores['rows'])
    counts['issues']+=len(issues)
    counts['hits']+=hits
    counts['caught']+=hits>0
    counts['pass_loss' if not issues else 'fail_loss']+=loss>0
    group='fail' if issues else 'pass'
    query=(D/'queries'/f'{k}.txt').read_text()
    raw=json.loads(label['artifact'])
    detail='<p>人工原始备注</p>'+(''.join(f'<div>{names[d]} · {e(label[d])}　{e(str(raw.get(d+"_note","")))}</div>' for d in dims if 'fail' in label[d]) or '<p>八项均通过</p>')
    for x in issues:
        d=x['dimension']
        counts[d]+=1
        counts[d+'_hit']+=bool(x['match'])
        if x['match']:assert scores['rows'][int(x['rule'])-1][0]<1
        detail+=f"""<p><strong>{names[d]} · {'命中 #'+str(x['rule']) if x['match'] else '漏检'}</strong>　{e(x['why'])}</p>"""
    for x in checks:
        if x['key']==k and x['human']=='pass':
            detail+=f"""<p>人工通过 · {names[x['dimension']]}　{e(x['why'])}</p>"""
    table=''
    for i,(term,r) in enumerate(zip(scores['terms'],scores['rows']),1):
        table+=f'<tr class="{"loss" if r[0]<1 else ""}"><td>{i}</td><td>{e(term)}</td><td>{r[0]}</td><td>{e(r[1])}</td></tr>'
    links=' '.join(f'<a href="{p.relative_to(D)}" target="_blank">{p.stem}</a>' for p in sorted((D/'clean-judge/runs'/k).glob('E*.png')))
    rows.append(f"""<details class="{group}"><summary><b>{k.upper()}</b> {e(query[:33])}… <span>{'命中 '+str(hits)+' / '+str(len(issues)) if issues else '人工全通过'}　·　模型扣 {loss} 项</span></summary>
    <p>{e(query)}</p><p>{e(label['source'])}　<a target="_blank" rel="noopener" href="{quote(read(D/'inputs.json')[k])}">原始网页</a>　评测截图 {links}</p>
    {detail}<table><tr><th>#</th><th>规则与判据</th><th>分</th><th>模型依据</th></tr>{table}</table></details>""")
save(D/'summary.json',counts)
print(counts)
(D/'index.html').write_text('''<!doctype html><meta charset="UTF-8"><title>K 线 · 人工与模型对照</title>
<style>body{font:15px/1.6 system-ui;background:#f4f6f8;color:#19344c;margin:4% auto;width:92%;max-width:1200px}
b,a,strong{color:#006f6a}summary{cursor:pointer;padding:12px 0}summary span{float:right;font-weight:bold}details{padding:6px 18px;margin:8px 0;background:white;border-radius:8px}td,th{text-align:left;padding:9px;border-bottom:1px solid #ddd;vertical-align:top}td:nth-child(2){width:60%}.loss{background:#fff2de}h1{margin-bottom:0}header{background:#11334a;color:white;padding:20px;border-radius:12px}button{padding:8px 14px;margin:14px 5px;border:1px solid #bbb;background:white;border-radius:6px;cursor:pointer}</style>
<header>K LINE / V1　　24 份单页交付<h1>人工缺陷与模型扣分对照</h1>'''+f"""按同类同位置的问题匹配，命中 {counts['hits']} / {counts['issues']} 个失败维度，覆盖 {counts['caught']} / 16 份问题交付。</header>
<p>分层抽样，另外 8 份为人工全通过对照。橙色为模型扣分，可能涉及八维以外的金融要求。仅提供已归档交付，无法还原缺失的最终回复。点击行查看判据。</p>"""+
''.join(f"""<button onclick="document.querySelectorAll('details').forEach(d=>d.hidden=!d.matches('{f}'))">{t}</button>""" for f,t in [('details','全部'),('.fail','人工发现问题'),('.pass','人工全通过')])+''.join(rows))
