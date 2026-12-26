"""Build a local audit board. Join frozen review targets after browser execution."""
from html import escape
import os
from pathlib import Path
import sys
from urllib.parse import quote
from .p0_replay import HOME,OUT,read,jobs
from .impact_report import TARGETS
from .impact_agent import observed

EXTRA={
 'd157d50447':'stale','b3cb646f62':'stale','acd28510eb':'stale','9616b7ee2b':'stale',
 '1cda3b4af1':'range_switch','2b415f29f8':'adjustment_label',
 'fa6776becd':'trade_wins signal_timing','f610fe7586':'peak_volume'}
LABEL=dict(stale='同点日期不一致',range_switch='周期切换',adjustment_label='复权标识',
           trade_wins='胜率',signal_timing='成交时点',peak_volume='放量比例',brush='拖选丢失',
           empty='行情消失',overlay='浮窗遮挡',pan='平移受限',day_sum='天数合计',
           close_extreme='极值日期',holding_period='持股时长')
def link(path,label):
    assert path.is_file(),path
    return f'<a target="_blank" rel="noopener" href="{quote(os.path.relpath(path,OUT))}">{escape(label)}</a>'
def build(stage=None):
    stages=[stage] if stage else ["fallback4","fallback3","pancheck","final"]
    pages=jobs()
    rows=[]
    outcomes=[]
    for x in read(HOME/'real50/items.json'):
        k=x['k']
        targets=[(a['code'],a['level']) for a in x['refs']]
        if k in EXTRA:targets.append((EXTRA[k],'S2' if EXTRA[k]=='peak_volume' else 'S1'))
        rows.append((k,'真实页',x['q'],x['result'],targets))
    for x in read(HOME/'impact01/board/rows.json'):
        if x['group'] not in ('C1','C2','独立对照'):continue
        code=TARGETS.get(x['title'],'overlay' if '量柱' in x['title'] else 'pan')
        rows.append((x['k'],x['group'],x['name']+' · '+x['title'],x['r'],[(code,x['truth'])]))
    cards=[]
    for k,g,q,old,targets in rows:
        folder=next(OUT/s/k for s in stages if (OUT/s/k/'result.json').exists())
        r=read(folder/'result.json')
        assert 'error' not in r and all('error' not in a for a in r['coverage'].values() if isinstance(a,dict))
        real=g=='真实页'
        def hit(data,code,level):
            fs=data['findings']
            if level in ('OK','S3'):return not any(f['level'] in ('S0','S1') for f in fs)
            return all(any(a['code']==c and a['level']==level for a in fs) for c in code.split())
        tags=['real' if real else 'control']
        badges=[]
        for code,level in targets:
            pre,post=hit(old,code,level),hit(r,code,level)
            outcomes.append((real,level,pre,post))
            title='无重判' if level in ('OK','S3') else '、'.join(LABEL.get(c,c) for c in code.split())
            if not pre and post:tags.append('fixed')
            badges.append(f'{level} {title}　{"✓" if pre else "×"} → {"✓" if post else "×"}')
        if k=='aed6e95feb' and not any(a['code']=='pan' for a in r['findings']):
            badges.append('平移误报已撤销')
            tags.append('fixed')
        agent=r['coverage'].get('agent')
        info=''
        if agent:
            assert observed(agent['history'],r.get('reference'))==agent['witness']
            info='补证 '+agent['status']+' · 参考 '+str(agent['witness']['reference'])+' · 观察 '+str(agent['witness']['observed'])
            tags.append('agent')
        other=[a for a in r['findings'] if not any(a['code'] in c.split() for c,l in targets)]
        if real and other:tags.append('extra')
        if k=='b7aea9f9c1' and (OUT/'verify'/k/'empty.jpg').exists():
            info+=' 新发现，第二次独立浏览器复测也出现空白。'
        if k=='59a3e1aa9b':info+=' 需复核。十字线与浮窗同步移动，可能保留了选中日期。'
        def findings(d):
            return ''.join('<p><b>'+escape(f["level"]+' '+LABEL.get(f['code'],f['code']))+'</b> '+escape(f['why'])+'</p>' for f in d['findings']) or '未触发'
        links=[link(Path(pages[k]['path']),'原产物'),link(folder/'result.json','检测记录')]
        if (OUT/'verify'/k/'empty.jpg').exists():
            links.append(link(OUT/'verify'/k/'empty.jpg','复测空白'))
        for f in sorted(folder.glob('*')):
            if f.suffix in ('.jpg','.png') or f.name=='consistency.json':links.append(link(f,f.stem))
        cards.append(('fixed' not in tags,not real,not bool(r['findings']),f"""<article data-tags="{' '.join(tags)}">
        <small>{g}　{k}　{'　·　'.join(badges)}</small><h3>{escape(q[:130])}</h3>
        <div class="grid"><section>原版{findings(old)}</section><section>本次{findings(r)}</section></div>
        <strong>{escape(info)}</strong><footer>{' '.join(links)}</footer></article>"""))
    before=sum(a for real,l,a,b in outcomes if real and l!='S2')
    after=sum(b for real,l,a,b in outcomes if real and l!='S2')
    n=sum(real and l!='S2' for real,l,a,b in outcomes)
    fixed=sum(real and not a and b for real,l,a,b in outcomes)
    print(len(rows),before,after,n,fixed,[x for x in outcomes if not x[3]])
    (OUT/'index.html').write_text(HEAD+f'<h2>已知 S0 / S1　{before}/{n} → {after}/{n}　 ·　补回 {fixed} 组漏检（含 S2）</h2>'+FILTER+''.join(c[-1] for c in sorted(cards))+SCRIPT)
HEAD="""<!doctype html><meta charset=utf-8><title>K 线 · P0 回归</title><style>
body{background:#f2f5f6;color:#132e39;margin:3% auto;width:92%;max-width:1140px;font:15px/1.6 system-ui}
article,nav{background:white;border-radius:12px;margin:14px 0;padding:18px}nav{position:sticky;top:0;border-bottom:2px solid #23756c}
input,select{padding:9px;margin-right:10px}small,strong,h2{color:#087463}h3{margin:7px 0}.grid{display:grid;grid-template-columns:1fr 2fr;gap:18px}section{background:#f6f8f9;padding:12px;color:#526274}p{margin:6px 0;color:#182f40}footer{margin-top:10px}a{color:#15619a;display:inline-block;margin-right:10px}b{color:#a64223}</style><h1>K 线质检 · P0 回归</h1>"""
FILTER="""50 份真实页与 24 份对照。✓ 表示符合预设目标。只统计已复核问题，胜率与成交日须同时检出。其他发现供审阅，不计入命中或 RL 分数。
<nav><select><option value="">全部</option><option value="fixed">补回漏检或纠正误报</option><option value="agent">模型补证</option><option value="extra">有额外发现</option><option value="real">真实产物</option><option value="control">对照</option></select><input placeholder="搜索股票、问题、编号"><span></span></nav>"""
SCRIPT="""<script>
const $=s=>document.querySelector(s);
function filter(){let n=0;document.querySelectorAll('article').forEach(a=>{a.hidden=!a.dataset.tags.includes($('select').value)||!a.textContent.includes($('input').value.trim());n+=!a.hidden});$('span').textContent=n+' 份产物'}
$('select').onchange=$('input').oninput=filter;filter()</script>"""
if __name__=='__main__':build(*sys.argv[1:])
