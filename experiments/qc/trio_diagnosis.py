from .trio_truth import D,read,evidence
from .merge_report import csvout
from collections import Counter
from itertools import combinations
from html import escape
from statistics import mean
from urllib.parse import quote
import os
from pathlib import Path

def audit():
    rows=[];extra=[];cards=[]
    tag={'yes':'存在','no':'反证','unknown':'证据不足','normal':'正常或偏好','defect':'缺陷','unclear':'影响存疑'}
    for a in ('base','blind'):
        d=D/a
        gold=read(d/'gold.json')
        for k,p in read(d/'pages.json').items():
            name=k+'.json'
            refs=read(d/'checks/matches/result'/name)
            if not refs and gold[k]['kind']!='fail':continue
            items=refs or [dict(issue=x,hit='') for x in gold[k]['notes'].values()]
            def checks(m):
                f=D/'truth'/m/a/name
                if m=='B':f=second
                assert f.exists(),f
                return read(f)
            second=next(D/'truth'/t/a/name for t in ('B','Bsingle','Bcompact','Blow') if (D/'truth'/t/a/name).exists())
            A,B=checks('A'),checks('B')
            assert len(items)==len(A)==len(B)
            def link(f,t):return '<a href="'+quote(os.path.relpath(f,D))+'">'+escape(t)+'</a>'
            pics='　'.join(link(f,n) for n,f in evidence(d,k).items())
            for i,(x,u,v) in enumerate(zip(items,A,B),1):
                status='双审支持缺陷' if u[1:3]==v[1:3]==['yes','defect'] else '现象存在，双审认为正常' if u[1:3]==v[1:3]==['yes','normal'] else '现象存在，影响有分歧' if u[1]==v[1]=='yes' else '双审有反证' if u[1]==v[1]=='no' else '结论相反' if {u[1],v[1]}=={'yes','no'} else '证据不全'
                row=dict(arm=a,key=k,index=i,issue=x['issue'],status=status,match=x['hit'],flash=u[1],flashImpact=u[2],flashWhy=u[3],neonMode=second.parent.parent.name,neon=v[1],neonImpact=v[2],neonWhy=v[3])
                (rows if refs else extra).append(row)
                title=escape(status+' ｜ '+k+' ｜ '+x['issue'])
                body=link(p['path'],'查看产物')+'　'+escape('原匹配 '+(x['hit'] or '未命中') if refs else '原拆项未纳入')+'<p>'+escape(' / '.join(gold[k]['notes'].values()))+'</p>'
                for model,r in [('Flash',u),('Neon '+second.parent.parent.name,v)]:
                    body+='<p>'+escape(f'{model} · {tag[r[1]]} · {tag[r[2]]} ｜ {r[3]}')+'</p>'
                cards.append((status,'<details><summary>'+title+'</summary>'+body+pics+'</details>'))
    csvout(D/'truth.csv',rows);csvout(D/'extra_notes.csv',extra)
    sections='<p>已验证的反例　<a href="zoom_control.json">双轴缩放控制实验</a>。同一日期窗口的 24 根蜡烛价格在 5.05 至 6.40，纵轴缩至 6.60 至 7.22 时无一进入视野，恢复纵轴后全部可见。不能据此认定渲染失败。</p><p>Neon B 使用 High，Bsingle 为逐条复核，Bcompact 使用较少截图，Blow 为低推理重试。</p>'
    assert len(rows)==314 and len(extra)==5
    for t in sorted(set(x['status'] for x in rows+extra)):
        n=sum(x['status']==t for x in rows)
        r=[x for x in rows if x['status']==t]
        print(t,n,sum(bool(x['match']) for x in r))
        if t=='双审支持缺陷':csvout(D/'consensus_misses.csv',[x for x in r if not x['match']])
        sections+=f'<h2>{t} · 原清单 {n} 条</h2>'+''.join(c for s,c in cards if s==t)
    (D/'truth.html').write_text("""<!doctype html><meta charset=utf-8><title>人工意见复核</title><style>body{max-width:1060px;margin:auto;color:#143149;background:#f0f5f8;font:16px/1.6 system-ui}details{background:white;padding:12px;margin:6px}summary{cursor:pointer}a{color:teal}</style><h1>人工意见复核</h1><p>原清单 314 条，另附 5 份原拆项遗漏的单独反馈。点击展开原备注、独立判断和截图。模型共识不等于专家金标，反证和争议请结合原图核查。</p><a href="truth.csv">原清单明细</a>　<a href="consensus_misses.csv">双审支持但未扣分</a>　<a href="ties.csv">四种分数</a>　<a href="extra_notes.csv">补充反馈</a>　<a href="index.html">原评测看板</a>"""+sections)
    print('extra',Counter(x['status'] for x in extra))

def scores():
    cases=[]
    for a in ('base','blind'):
        d=D/a
        for k,x in read(d/'gold.json').items():
            r=read(d/'B/reviewed/results'/(k+'.json'))
            c=dict(arm=a,key=k,kind=x['kind'],**r['rewardCounts'],**{t:round(v*100,6) for t,v in r['rewardScores'].items()})
            cases.append(c)
    csvout(D/'ties.csv',cases)
    for n in (77,88):
        hist=Counter()
        for c in cases:
            if c['B']!=n:continue
            checks=read(D/c['arm']/'checks/inspect/result'/(c['key']+'.json'))
            hist[sum(v=='yes' and s in ('S0','S1') for _,v,s,_ in checks)]+=1
        print(n,'independent serious',hist)
    for t in 'ABCD':
        pairs=list(combinations(cases,2))
        ties=[(x,y) for x,y in pairs if x[t]==y[t]]
        cross=[(x,y) for x in cases if x['kind']=='pass' for y in cases if y['kind']=='fail']
        print(t,len(set(x[t] for x in cases)),len(ties),len(pairs),sum(x[t]==y[t] for x,y in cross),mean((x[t]>y[t])+.5*(x[t]==y[t]) for x,y in cross))
    print(Counter(x['B'] for x in cases).most_common(10))
    for n in (77,88):print(n,Counter(x['kind'] for x in cases if x['B']==n))
if __name__=='__main__':audit();scores()
