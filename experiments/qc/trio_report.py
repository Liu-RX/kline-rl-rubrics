"""Summarize scored products, human-note matching and independent model reviews."""
from .merge_run import HOME,read
from .merge_report import csvout
from .quality_scores import causes,scores
from html import escape
from collections import Counter
from statistics import mean
from pathlib import Path
import os
from urllib.parse import quote

root=HOME/'trio200'
def link(path,name):
    return '<a href="'+quote(os.path.relpath(path,root))+'">'+name+'</a>'
def report(name):
    d=root/name
    pages=read(d/'pages.json')
    gold=read(d/'gold.json')
    results=[];issues=[];charges=[];cards=[];confirmed=[];decisions=[]
    for k,p in pages.items():
        f=k+'.json'
        r=d/'B/reviewed/results'/f
        m=d/'checks/matches/result'/f
        a=d/'checks/inspect/result'/f
        if not r.exists():continue
        item=read(r)
        sc=scores(item)['fixed']
        assert abs(item['score']*100-sc)<.001
        probe=item.get('stateReview',{}).get('row',{})
        row=dict(arm=name,key=k,kind=gold[k]['kind'],score=sc,sites=probe.get('locations',0),marks=probe.get('identified',0),
                 added=sum(not x['same'] for x in probe.get('accepted',[])),held=len(probe.get('held',[])))
        results.append(row)
        body=link(p['path'],'原始产物')+'　'+link(r,'评分账本')+'<p>'+escape(p['query'])+'</p>'
        if 'folder' in probe:
            evidence=Path(probe['folder'])/'evidence.json'
            if evidence.exists():
                body+=link(evidence,'错行测量记录')
                for pic in sorted(evidence.parent.glob('site*.jpg')):body+='　'+link(pic,pic.stem)
        body+='<h4>人工反馈与实扣匹配</h4>'+escape(' / '.join(gold[k]['notes'].values()))
        if m.exists():
            for t in read(m):
                issues.append(dict(arm=name,key=k,**t))
                body+='<p>'+escape(t['level']+' · '+(t['hit'] or '漏检')+' · '+t['issue'])+'</p>'
        extra=d/'checks/align/result'/f
        if extra.exists():
            for x in read(extra):
                decisions.append(dict(arm=name,key=k,**x))
                if x['status']=='confirmed':confirmed.append(x)
                body+='<p>'+escape(('人工' if x['source']=='refs' else '独立盲查')+' · '+x['issue']+' · '+x['status']+' · '+x['basis']+' · '+(x['hit'] or '未匹配'))+'</p>'
        body+='<h4>实际扣分及 Flash 复核</h4>'
        audit={x[0]:x[1:] for x in read(a)} if a.exists() else {}
        for uid,level,why in causes(item):
            status,grade,note=audit.get(uid,['pending','',''])
            charges.append(dict(arm=name,key=k,id=uid,level=level,why=why,status=status,grade=grade,note=note))
            body+='<p>'+escape(f'{uid} · {level} · {why}')+'<br><small>'+escape(status+' '+grade+' '+note)+'</small></p>'
        cards.append((sc-101*row["added"],k,f'<details><summary>{sc} 分 ｜ {k} ｜ 人工 {row["kind"]} ｜ '+escape(p['query'][:52])+'</summary>'+body+'</details>'))
    severe=[x for x in issues if x['level']!='S2']
    def rate(xs):return f"{sum(bool(x['hit']) for x in xs)}/{len(xs)}"
    if not results:return ''
    metrics=dict(n=len(results),mean=round(mean(x['score'] for x in results),2),
                 human=rate(issues),severe=rate(severe),audit=dict(Counter(x['status'] for x in charges)),
                 sampled=sum(x['sites']>=2 for x in results),verified=sum(x['marks']>=2 for x in results),
                 added=sum(x['added'] for x in results),held=sum(x['held'] for x in results))
    print(name,metrics,'verified severe',rate(confirmed))
    for g in ('fail','pass'):
        s=[x['score'] for x in results if x['kind']==g]
        if s:print(g,len(s),mean(s))
    for key,data in [('scores',results),('issues',issues),('charges',charges),('severe',decisions)]:
        if data:csvout(root/(name+'_'+key+'.csv'),data)
    links='　'.join(link(root/(name+'_'+s+'.csv'),t) for s,t in [('scores','分数'),('issues','人工逐项'),('charges','实扣复核'),('severe','严重候选')] if (root/(name+'_'+s+'.csv')).exists())
    return links+f'<h2>{name} · {metrics["n"]} 份 · 均分 {metrics["mean"]}</h2><p>人工意见命中 {rate(issues)}，其中人工意见初分严重项 {rate(severe)}。人工和独立盲查候选经 Neon 核验后，严重项命中 {rate(confirmed)}。两处可读 {metrics["sampled"]}，双干预成功 {metrics["verified"]}，新增错行扣分 {metrics["added"]}。</p>'+''.join(x[-1] for x in sorted(cards))
if __name__=='__main__':
    summary='<h2>两组结果</h2>'
    for a,title in [('base','基线'),('blind','新版')]:
        d=root/a
        docs=[read(f) for f in (d/'B/reviewed/results').glob('*.json')]
        if not docs:continue
        changes=[(x['score'],x['stateReview']['row']) for x in docs if x.get('stateReview',{}).get('row',{}).get('accepted')]
        summary+=f'<p>{title} · {len(docs)} 份 · 均分 {mean(x["score"]*100 for x in docs):.2f} · 错行采信 {len(changes)} 份</p>'
    if (root/'recheck-fixed.json').exists():
        summary+='<p>新增 S1 复现　'+link(root/'recheck-original.json','原版四处读数')+'　'+link(root/'recheck-fixed.json','修复副本四处读数')+'</p>'
    (root/'index.html').write_text("""<!doctype html><meta charset=utf-8><title>交易日核验 · 双批实验</title><style>body{background:#eef3f7;color:#142e40;max-width:1050px;margin:3em auto;font:16px/1.65 system-ui}details{background:white;padding:12px;margin:8px;border-radius:10px}summary{cursor:pointer}small,a{color:#007062}</style><h1>交易日核验 · Neon High · B 计分</h1><p>不同题的两批样本。人工意见由 Flash 拆分、定级并匹配实际扣分，复核判断为模型估计。yes 成立，no 反证或重复，unknown 证据不足。基线未启用错行检测。严重候选由 Neon 独立核验，confirmed 为证据支持，refuted 为有反证，minor 为较轻，unknown 为证据不足，duplicate 为重复。</p>"""+summary+report('blind')+report('base'))
