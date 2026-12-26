"""Post-score attachment of test identities, blinded judgments and user-facing evidence."""
from .scoring import *
from ..severity_report import TITLE,NAMES,LEVELS,measure
from .run import Path
from statistics import mean
from collections import Counter
import csv,shutil,zipfile
SITE=OUT/'board'
DIMS=dict(fetch='取数',basis='口径',math='计算',viz='视觉交互',knowledge='知识')
SUITES={'t1':('测试','松林'),'t2':('测试','月湾'),'d1':('调试','云帆'),'a':('C2','AAPL 冻结行情'),
        'r0':('C1','百润股份'),'r1':('C1','安井食品'),'r2':('C1','金龙鱼'),'f':('C1','山西汾酒')}
# Target IDs manually aligned to actual retained deductions after evaluation, never used to adjust scores.
HITS={'复权方向反转':'O3','最大回撤偏差 5 个百分点':'O6','收益率起始日错位':'O6',
      '最高价日期晚一天':'O5','股数缩小 100 倍':'O4'}
def assets(f,path):
    assert f.is_file(),f
    dest=SITE/path
    dest.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(f,dest)
    return path

def build():
    proof={**read(OUT/'proof.json'),**read(OUT/'finance_check.json')}
    data=[]
    for root in (BASE,OUT):
        pages=read(root/'pages.json')
        labels=read(root/'labels.json')
        for key in [*labels,*[k for k in pages if k not in labels]]:
            p=pages[key];q=p['q'];v=labels.get(key);kind=v.get('kind','') if v else ''
            suite,name=SUITES[q]
            if not v:suite='历史'
            folder=root/'final/results'
            src=folder/(key+'.json');a=OUT/'audit'/src.name
            d=read(src)
            s=calc(d,read(a)['groups'])
            source=Path(p['path'])
            item=dict(id=key,q=q,suite=suite,name=name,kind=kind,query=p['query'],
                      level=v['level'] if v else '—',title=(TITLE[kind] if kind else v['desc']) if v else '历史原件',
                      page=assets(source,'products/'+key+'/'+source.name),
                      rules=assets(root/'rules'/(q+'.json'),f'rules/{suite}-{q}.json'),
                      result=assets(src,'results/'+src.name),**s)
            if (source.parent/'quotes.csv').exists():
                item['csv']=assets(source.parent/'quotes.csv',f'products/{key}/quotes.csv')
            for i,c in s['claims'].items():
                ref=str(c['ref']).removeprefix('E')
                shots=root/('visual/supplement' if i.startswith('V') else 'runs')/key
                f=next((x for x in shots.glob(f'E{ref}.*') if x.suffix in ('.jpg','.png')),None) if ref.isdigit() else None
                if f:item['claims'][i]['image']=assets(f,f'evidence/{key}/{i}{f.suffix}')
            if kind:
                info=read(BASE/'oracle.json')[key]
                if kind=='pan' and q=='t2':item['title']='左拖后空白'
                item['proof']=f"原始极值 {info['expected']:.2f}，页面 {info['shown']:.2f}。放大 → 右拖 → 左拖，区间为 "+' → '.join(info[k] or '图表空白' for k in ('zoom','right','left'))
                if kind=='axis':item['proof']='常驻面板遮住整个主图价格轴及部分蜡烛，属于严重阅读损害。'
                if kind=='date':item['proof']='左端日期刻度裁切，完整日期仍可通过区间与悬停查看。'
                if kind=='style':item['proof']='仅将阳线由实心改为空心，颜色和数值保持一致。'
                if kind in ('axis','pan','value','date'):item['hit']='命中'
                if q=='t2' and kind in ('value','axis'):item['proof']+=' 注意，同题所有页面均无量轴数字刻度，只有部分版本被扣此项。'
                if q=='t1' and kind=='value':item['proof']+=' 另有同题量轴刻度的非目标扣分。'
            elif v:
                item['proof']=proof[key]
                item['picture']=assets(OUT/'proof'/(key+'.png'),f'evidence/{key}/proof.png')
                if item['level']!='OK':
                    hit=HITS.get(item['title'])
                    if hit:assert hit in s['claims']
                    item['hit']='命中 '+hit if hit else '部分命中' if q=='r1' else '漏检'
                if q=='r1' and item['level']=='S1':item['proof']+=' 只扣遮挡，未认定跨区间残留。'
                if q=='f' and item['level']=='S0':item['proof']+=' 原件还存在右拖受限。'
            else:
                item['proof']='上轮同一真实页面的单独评测，供对比模型波动。缺完整最终回复及市场参照，不将日期推断视为已验证事实。'
            if q.startswith('r') or q=='f':item['proof']+=' 仅验证交互；“未来数据”或归档缺答类判罚缺独立证据。'
            data.append(item)
    assert len(data)==len(set(x['id'] for x in data))==42
    return data

def cmp(a,b):
    return '同分' if abs(a-b)<1e-7 else '同向' if a<b else '反向'

def stats(data):
    out=[]
    for mode in range(5):
        def score(d):return d['merged'] if mode==4 else d['scores'][mode]
        overall={}
        for suite in ['测试','调试']:
            groups=[]
            for q in sorted({x['q'] for x in data if x['suite']==suite}):
                groups.append(measure({x['kind']:score(x) for x in data if x['q']==q}))
            overall[suite]={f:dict(Counter(v for g in groups for v in g[f].values())) for f in ('primary','secondary')}
            overall[suite]['gap']={k:mean(g['losses'][k] for g in groups) for k in LEVELS}
        for suite in ['C1','C2']:
            sample=[x for x in data if x['suite']==suite]
            base={x['q']:score(x) for x in sample if x['level']=='OK'}
            overall[suite]=dict(Counter(cmp(score(x),base[x['q']]) for x in sample if x['level']!='OK'))
        out.append(overall)
        print(mode,overall['测试'],overall['C1'],overall['C2'])
    return out

def write():
    data=build()
    metrics=stats(data)
    print('merged',sum(len(x['claims']) for x in data),sum(len(x['lines']) for x in data),sum(x['merged']>x['scores'][0]+1e-6 for x in data))
    save(SITE/'metrics.json',metrics)
    save(SITE/'items.json',data)
    with (SITE/'scores.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['分组','题目','交付','预设等级','目标命中','原判','只去重','五维加权','分级扣分','封顶','封顶新增损失','归并后扣分','实测','本地产物'])
        for x in data:
            a,b,c,d=x['scores']
            w.writerow([x['suite'],x['name'],x['title'],x['level'],x.get('hit','—'),round(a,2),round(x['merged'],2),b,c,d,x['capLoss'],
               ' | '.join('+'.join(g['ids'])+' '+g['level']+' '+g['why'] for g in x['lines']),x['proof'],x['page']])
    template=Path(__file__).with_name('board.html')
    if not template.exists():return
    payload=json.dumps(dict(rows=data,stats=metrics,dims=DIMS),ensure_ascii=False).replace('</','<\\/')
    (SITE/'index.html').write_text(template.read_text().replace('/*DATA*/',payload))
    with zipfile.ZipFile(OUT/'ABC.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
        for f in sorted(SITE.rglob('*')):
            if f.is_file():z.write(f,Path('ABC')/f.relative_to(SITE))
if __name__=='__main__':write()
