from .sample import D,PREV,dims,read,save
from .judge import MODELS
from kline.legacy.human_qc import RULES
from html import escape as esc
from urllib.parse import quote
from pathlib import Path
import json

names=dict(zip(dims,['蜡烛遮挡','轴文字','元素遮挡','边缘裁切','交互','蜡烛绘制','内容及坐标','易用性']))
def report(base,labels,matched,start,prefix):
    count=hits=bad=caught=controls=alerts=warnings=total=full=0
    stats={d:[0,0] for d in dims}
    content=''
    for i,label in enumerate(labels):
        if i<start:continue
        key=f'{prefix}{i:02}'
        path=read(base/'inputs.json')[key]
        data=read(base/'v2'/MODELS[-1]/(key+'.json'))
        assert data['model']==MODELS[-1]
        found=data['findings']
        raw=json.loads(label['artifact'])
        cells=[m for m in matched if m['key']==key]
        assert sorted(m['field'] for m in cells)==sorted(d for d in dims if 'fail' in label[d]),key
        h=sum(bool(m['hit']) for m in cells)
        hits+=h
        count+=len(cells)
        caught+=int(h>0)
        bad+=int(bool(cells))
        full+=int(h>0 and h==len(cells))
        controls+=int(not cells)
        total+=len(found)
        if not cells:
            alerts+=int(bool(found))
            warnings+=len(found)
        sub=base.relative_to(D)
        q=(base/'samples'/label['id']/'query.txt').read_text()
        title=f'命中 {h}/{len(cells)}' if cells else '人工全通过'
        content+=f"""<details class="{'issue' if cells else 'control'}"><summary><b>{key.upper()}</b>　{esc(q[:32])}… <span>{title}　·　候选 {len(found)}</span></summary>
        <p>{esc(q)}</p><a target="_blank" rel="noopener" href="{quote(str(sub/path))}">打开交付 HTML</a>　{esc(label['source'])}<h3>人工反馈及独立匹配</h3>"""
        for m in cells:
            d=m['field']
            stats[d][1]+=1
            stats[d][0]+=int(bool(m['hit']))
            assert 0<=m['hit']<=len(found)
            why=raw.get(d+'_note') or label[d]
            content+=f"""<p><b>{names[d]} · {'命中 #'+str(m['hit']) if m['hit'] else '漏检'}</b>　{esc(str(why))}<br>{esc(m['why'])}</p>"""
        if not cells:content+='人工八项全部通过。模型提示待核实。'
        content+='<h3>模型报告的候选问题</h3>'
        for j,m in enumerate(found,1):
            content+=f"""<p>#{j}　{esc(m['shot'])}　{'偏好风险' if m.get('risk') else '缺陷候选'}　{esc(m['why'])}</p>"""
        content+='<div class="shots">'
        for s in read(base/'shots'/key/'log.json')['shots']:
            uri=str(sub/'shots'/key/(s+'.jpg'))
            content+=f'<a target="_blank" href="{uri}"><img loading="lazy" src="{uri}">{s}</a>'
        content+='</div></details>'
    result=dict(hits=hits,count=count,bad=bad,caught=caught,full=full,controls=controls,alerts=alerts,warnings=warnings,total=total,stats=stats)
    print(prefix,result)
    save(base/'summary.json',result)
    return f'<h2>命中 {hits}/{count} 个失败维度，发现 {caught}/{bad} 份问题交付</h2><p>人工全部通过的 {controls} 份中，有 {alerts} 份被提示，共 {warnings} 条候选。</p>'+content

if __name__=='__main__':
    main=report(D,read(D/'labels.json'),read(D/'match1.json')+read(D/'match2.json'),2,'n')
    old=report(D/'replay',read(PREV/'labels.json'),read(D/'paired.json'),0,'h')
    page="""<!doctype html><meta charset="utf-8"><title>人工质检 · 缺陷对照</title><style>
    body{font:15px/1.6 system-ui;background:#f1f5f7;color:#123049;max-width:1140px;width:92%;margin:32px auto}
    header{background:#11334a;color:white;padding:24px;border-radius:12px}h1{margin:0}summary{cursor:pointer;padding:12px 0}span{float:right;color:#557084}details{padding:6px 18px;margin:8px 0;background:white;border-radius:8px}
    b,a{color:#00746b}.shots{display:flex;flex-wrap:wrap;gap:14px}.shots a{width:22%}img{width:100%;height:130px;object-fit:contain;background:#eee}button{padding:9px;margin:14px 6px 4px 0;background:white;border:1px solid #adc1cd;cursor:pointer;border-radius:8px}</style>
    <header>人工标注 / K 线专项复核<h1>人工缺陷与模型取证</h1>独立留出坏例完整覆盖 138/150　·　Gemini 3.8 Flash　·　候选问题不直接扣分</header>
    <p>每个失败维度按对象及问题匹配，同格多个问题至少命中一个计一次。模型额外发现可能是漏标、偏好或误报。点击行查看原始网页和截图。</p>
    <button onclick="fresh.hidden=false;paired.hidden=true">新调试集 · 32</button><button onclick="fresh.hidden=true;paired.hidden=false">原调试集 · 24</button>
    <button onclick="document.querySelectorAll('details.issue').forEach(x=>x.hidden=!x.hidden)">切换问题样本</button>
    <button onclick="document.querySelectorAll('details.control').forEach(x=>x.hidden=!x.hidden)">切换对照样本</button>"""
    (D/'index.html').write_text(page+'<section id="fresh">'+main+'</section><section id="paired" hidden>'+old+'</section>')
