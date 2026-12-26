"""Join labels after adjudication. Never imported during inference."""
from collections import Counter
from html import escape
from pathlib import Path
from statistics import mean
from urllib.parse import quote
import csv,json
from .severity import OUT, LEVELS, read, save

NAMES={'d1':'云帆','t1':'松林','t2':'月湾','r0':'百润股份','r1':'安井食品','r2':'金龙鱼'}
TITLE=dict(base='正常',repeat='正常复测',style='空心阳线',date='首个日期裁切',axis='面板遮价格轴',pan='拖动失效',value='极值偏差 20%')
ORDER=('axis','pan','value')
def compare(a,b):
    return '同分' if abs(a-b)<1e-8 else '同向' if a<b else '反向'

def measure(scores):
    ref=mean([scores['base'],scores['repeat']])
    primary={severe+'-'+name:compare(scores[severe],other) for severe in ORDER
             for name,other in [('正常',ref),('S3',scores['style']),('S2',scores['date'])]}
    secondary={k:compare(scores[k],scores['axis']) for k in ('value','pan')}
    return dict(reference=ref,noise=abs(scores['base']-scores['repeat']),
                losses={k:ref-scores[k] for k in scores},primary=primary,secondary=secondary)

def link(f,title):
    assert f.is_file(),f
    return f'<a target="_blank" rel="noopener" href="{quote(str(f.relative_to(OUT)))}">{escape(title)}</a>'

def compile_records():
    pages=read(OUT/'pages.json');labels=read(OUT/'labels.json');oracle=read(OUT/'oracle.json')
    groups={q:{} for q in NAMES}
    for k,p in pages.items():
        q=p['q'];v=labels.get(k,{})
        path=OUT/'final/results'/f'{k}.json'
        d=read(path)
        assert len(d['mandatory']['rows'])==8
        losses=[]
        for i,(term,row) in enumerate(zip(d['objectiveTerms'],d['objective']),1):
            if row[0]<1:losses.append(f'<p><strong>客观 {i}</strong>　{escape(row[1])}</p>')
        folder=OUT/'visual/supplement'/k
        for i,g in enumerate(d['groups'],1):
            if g['value']==1:continue
            img=next(folder.glob('E%d.*'%g['ref']))
            losses.append(f'<p><strong>复核 #{i}</strong>　{link(img,"截图")}　{escape(g["why"])}</p>')
        assert abs((sum(r[0] for r in d['objective'])+d['visualWeight']*d['visual'])/
                   (len(d['objective'])+d['visualWeight'])-d['score'])<1e-8
        kind=v.get('kind','real')
        groups[q][kind]=dict(score=d['score']*100,visual=100*d['visual'],key=k,
            product=link(Path(p['path']),'打开交付'),result=link(path,'判分记录'),
            objective_loss=100*sum(1-r[0] for r in d['objective'])/(len(d['objective'])+d['visualWeight']),
            visual_loss=100*(1-d['visual'])*d['visualWeight']/(len(d['objective'])+d['visualWeight']),
            shots=len(d['shots']),losses=''.join(losses) or '<p>无扣分</p>',query=p['query'],
            expected=oracle.get(k,{}))
    return groups

def summary(groups):
    metrics={}
    for q in ['d1','t1','t2']:
        scores={k:groups[q][k]['score'] for k in LEVELS}
        metrics[q]=dict(scores=scores,**measure(scores))
    for split,qs in [('dev',['d1']),('test',['t1','t2'])]:
        out=metrics[split]={}
        for field in ('primary','secondary'):
            out[field]=dict(Counter(x for q in qs for x in metrics[q][field].values()))
        out['losses']={k:mean(metrics[q]['losses'][k] for q in qs) for k in LEVELS}
        out['noise']=[metrics[q]['noise'] for q in qs]
        print(split,out)
    save(OUT/'metrics.json',metrics)
    return metrics

def verdicts():
    for f in sorted((OUT/'final/results').glob('*.json')):
        k=f.stem; v=read(OUT/'labels.json').get(k,{})
        d=read(f)
        print(v.get('q',k),v.get('kind',''),round(d['score']*100,2),
              [f'R{i} '+r[1][:45] for i,r in enumerate(d['objective'],1) if r[0]<1],
              [(i,g['why'][:38]) for i,g in enumerate(d['groups'],1) if g['value']<1])

NATURAL={
'r0':('人工备注「无法拖动」','OK · 拖选成功','两次不同方向的拖选分别显示 09-24 至 10-15、10-13 至 10-21 的区间统计，且可清除。题面要求拖选时段，不能直接按平移验收。',['drag0','drag1']),
'r1':('人工备注含「事件标注点出，无法退出」','S1 · 持续遮挡','打开 07-15 事件后，移出、点击外部、Esc 和双击复位都未清除。框选 04-24 至 06-10 后，旧事件框仍遮挡主图。',['event','stale']),
'r2':('人工备注「蜡烛与柱体重叠、红色蜡烛空心」','S3 · 样式差异','半透明量柱与蜡烛叠画，未发现实质读数损失。空心阳线可辨，悬停和两次拖选正常。',['hover','drag0'])}

def details(row):
    return f"""<div class=links>{row['product']}　{row['result']}　{row['shots']} 张复核图　视觉 {row['visual']:.2f}%</div>{row['losses']}"""

def export(groups,metrics):
    with (OUT/'results.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream)
        writer.writerow(['用途','题目','页面','预设','改动','总分','相对正常均分损失','客观扣分','视觉折算扣分','产物','判分'])
        for q,data in groups.items():
            for kind,row in data.items():
                k=row['key']
                expected=metrics[q]['reference'] if q in metrics else None
                assert abs(row['score']+row['objective_loss']+row['visual_loss']-100)<1e-7
                writer.writerow([{'d':'调试','t':'测试','r':'真实核查'}[q[0]],NAMES[q],k,
                                 LEVELS.get(kind,'—'),TITLE.get(kind,'真实交付'),round(row['score'],4),
                                 round(expected-row['score'],4) if expected is not None else '',
                                 round(row['objective_loss'],4),round(row['visual_loss'],4),
                                 str(Path(read(OUT/'pages.json')[k]['path']).relative_to(OUT)),
                                 'final/results/'+k+'.json'])

def render():
    groups=compile_records()
    metrics=summary(groups)
    export(groups,metrics)
    test=metrics['test']
    def counts(field):
        d=test[field]
        return ' · '.join(str(d.get(k,0))+k for k in ['同向','同分','反向'])
    html=[Path(__file__).with_name('severity_style.txt').read_text(),f"""
    <header><span>基线 01　/　GEMINI 3.8 FLASH　/　0908baa</span>
    <h1>缺陷越严重，得分越低吗？</h1>
    <p>同题只改变一个条件。先对比两个测试题，再查看调试题与三份真实交付。</p>
    <a href="#pairs">查看逐项证据 ↓</a>　<a href="#real">查看真实样本 ↓</a>　<a href="results.csv" download>导出 24 份明细</a></header>
    <section><h2>测试组　·　14 份交付</h2>
    <div class=grid><div><small>S0、S1 与正常、S3、S2 相比</small><h3>{counts('primary')}</h3></div>
    <div><small>S0 与 S1 相比</small><h3>{counts('secondary')}</h3></div></div>
    <p>严重版本得分更低记为同向。比较共享样本，18 对来自 2 道题；两道题使用同一绘图实现。两次正常分差分别为 {test['noise'][0]:.2f}、{test['noise'][1]:.2f} 个百分点。</p>
    <h2>相对正常页的平均扣分</h2><small>单位为百分点，正值表示扣分。统计整页全部判罚，包括与预设缺陷无关的扣分。</small>"""]
    scale=max(1,*map(abs,test['losses'].values()))
    for kind in list(LEVELS)[2:]:
        delta=test['losses'][kind]
        html.append(f'<div class=bar><label>{LEVELS[kind]}　{TITLE[kind]}</label><aside><i class="{LEVELS[kind]}" style="width:{abs(delta)/scale*100:.3f}%"></i></aside><b>{delta:+.2f}</b></div>')
    html.append('</section><h2 id=pairs>同题对照 · 点击任一行查看依据</h2>')
    for q in ('t1','t2','d1'):
        m=metrics[q]
        data=groups[q]
        base=data['base']
        html.append(f"""<section><span>{'调试组' if q=='d1' else '测试组'}　/　{q}</span><h2>{NAMES[q]}　·　正常均分 {m['reference']:.2f}</h2>
        <p>{escape(base['query'])}</p>{link(OUT/'rules'/f'{q}.json','完整 Rubrics')}　{link(OUT/'samples'/base['key']/'quotes.csv','原始 CSV')}
        <div class="line sub"><small>预设条件</small><small>总分</small><small>扣分</small></div>""")
        for kind,level in LEVELS.items():
            row=data[kind];t=row['expected'];delta=m['losses'][kind]
            proof=f"原始极值 {t['expected']:.2f}，页面 {t['shown']:.2f}。"
            if kind in ('pan','base'):
                proof+='　放大 → 右拖 → 左拖：'+' → '.join(t[z] or '空白' for z in ('zoom','right','left'))
            extra=''
            if q=='t2' and kind in ('value','axis'):
                extra='同题所有版本都没有成交量轴数字刻度。此页因它被扣分，两份正常页客观项却均未扣。'
            elif q=='t1' and kind=='value':
                extra='最低价错误扣 8.33 分，另 1.39 分来自同题所有版本都缺少的成交量轴数字刻度。'
            elif q=='d1' and kind=='axis':
                extra='同一价格轴遮挡同时进入客观项和视觉项。'
            elif q=='t2' and kind=='pan':
                extra='客观项和视觉项都对同一拖动空白扣分。'
            elif q=='t1' and kind=='axis':
                extra='复核明确提及纵轴价格不可读，仅视觉项扣分。'
            heading='左拖后空白' if kind=='pan' and q=='t2' else TITLE[kind]
            html.append(f"""<details><summary><div class=line><div><b>{level}</b>　{heading}</div><strong>{row['score']:.2f}</strong><span>{delta:+.2f}</span></div></summary>
            <div class=card><p>独立实测　{proof}</p><strong>客观扣 {row['objective_loss']:.2f}　视觉折算扣 {row['visual_loss']:.2f}</strong><p>{extra}</p>{details(row)}</div></details>""")
        html.append('</section>')
    html.append('<h2 id=real>真实交付 · 对照人工备注与实际操作</h2><p>只对指定交互或版式做盲审，不为整份产物指定等级。归档缺少完整的最终回复和行情参照，请单独查验涉及事实的扣分。</p>')
    review={
        'r0':'本轮交互未误扣。进场研判被扣分，归档中缺最终回复，无法确认当时是否另作说明。',
        'r1':'模型扣了固定框遮挡，但引用的 E14 是悬停截图，未验证跨区间残留。该视觉问题仅影响总分 1.39 分。',
        'r2':'没有因空心阳线扣分。总分下降来自两条时间判罚。'
    }
    for q,(feedback,level,note,pics) in NATURAL.items():
        row=groups[q]['real']
        html.append(f"""<section><span>{level}</span><h2>{NAMES[q]}　·　总分 {row['score']:.2f}</h2>
        <p>{escape(row['query'])}</p><strong>{feedback}</strong><p>{note}</p><div class=grid>""")
        for suffix in pics:
            path=OUT/'natural_review'/f'{q}_{suffix}.png'
            assert path.is_file()
            html.append(f'<a href="{path.relative_to(OUT)}" target="_blank" rel="noopener"><img alt="{NAMES[q]}复现" src="{path.relative_to(OUT)}"></a>')
        caution=' 模型仅凭年份作出虚构认定，缺独立时点证据，保留原分供审计。' if q in ('r1','r2') else ''
        html.append(f'</div><blockquote>{review[q]}{caution}</blockquote>'+link(OUT/'rules'/f'{q}.json','完整 Rubrics')+details(row)+'</section>')
    html.append('<footer>实验基线 01　·　'+link(OUT/'metrics.json','配对统计')+'　'+link(OUT/'oracle.json','独立操作记录')+'　'+link(OUT/'labels.json','预设等级')+'</footer></html>')
    (OUT/'index.html').write_text(''.join(html))

if __name__=='__main__':render()
