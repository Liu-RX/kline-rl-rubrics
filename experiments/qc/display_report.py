"""Offline label audit and paired counterfactual. Never pass notes to the judge."""
from .display_probe import HOME, ROOT, OUT, pairs, read, save, RULES
from .root_review import aggregate
from .display_style import counterevidence
import re, csv, json
from html import escape

FIELDS='candle_text_overlap axis_text_overlap element_overlay edge_clipping interaction candle_render content_axis usability'.split()
FILL='空心|缺少颜色填充|无填充|缺失填充|没有填充|未填满'
def audit(row):
    a=json.loads(row['artifact'])
    notes={k:(a.get(k+'_note') or '').strip() for k in FIELDS if 'fail' in row[k]}
    def match(k,pat):
        return bool(re.search(pat,notes.get(k,''),re.I))
    flags={
        '日期重复':row['interaction']=='fail_dup' and match('interaction','日期|双日'),
        '固定悬浮位置':row['interaction']=='fail_follow' and match('interaction','固定|停在|停留|停止|始终停|悬浮在上面'),
        '缩放或平移留白':match('usability','(缩放|缩小|平移|滑动|拖动|拖拽).*?(空白|留白)') and match('usability','两侧|两边|左右|右侧|左侧|边界'),
        '蜡烛空心':match('candle_render',FILL),
        '灰色量柱':match('candle_render','(量|柱).{0,15}灰色|灰色.{0,15}(量柱|成交量)'),
        '浮窗遮挡图形':match('element_overlay','(悬浮|浮窗|弹窗).*?(遮挡|盖住).*?(K线|蜡烛|柱状图|图形|柱子)'),
        '模糊':row['usability']=='fail_blurry' and match('usability','糊|清晰'),
    }
    return notes,[k for k,v in flags.items() if v]

def inventory():
    with (ROOT.parent/'inventory.csv').open(encoding='utf-8-sig') as f:
        return {r['id']:audit(r) for r in csv.DictReader(f) if r['label_K']=='1'}

def challenge(key,g):
    f=OUT/key/'styles.json'
    if f.exists() and g['rule']==2 and g['value']<1:
        return counterevidence(read(f),g['why'])
    return ''

def score(key,mode):
    old=read(HOME/'results'/(key+'.json'))
    base=old['groups']
    groups=read(OUT/key/'review.json')['groups']
    added=[dict(g,rule=g['rule']+6) for g in groups if g['value']<1 and g['rule'] in mode and not (3 in mode and challenge(key,g))]
    def total(gs):
        return aggregate(8,gs,[])['minimum']['score']
    assert total(base)==old['reviewed']
    return total(base+added)

def report():
    inv=inventory()
    bad={k for k,(n,_) in inv.items() if n}
    print(len(inv),len(bad))
    all_flags=sorted({v for n,l in inv.values() for v in l})
    for names in [[v] for v in all_flags]+[['日期重复','固定悬浮位置','缩放或平移留白'],['日期重复','固定悬浮位置','缩放或平移留白','蜡烛空心','灰色量柱']]:
        ids=[k for k,(n,l) in inv.items() if set(names)&set(l)]
        print(names,len(ids),sum(len(inv[k][0])==1 for k in ids))
    with (OUT/'audit.csv').open('w',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow(['ID','失败字段数','候选分歧或缺项','失败备注'])
        for k,(n,l) in inv.items():
            if l:w.writerow([k,len(n),'、'.join(l),json.dumps(n,ensure_ascii=False)])
    rows=[]
    modes=[[],[1],[2],[1,2],[1,2,3]]
    counts=[[0,0,0] for _ in modes]
    for p in pairs():
        keys=[p[z] for z in ('pass_id','fail_id')]
        if not all((OUT/k/'review.json').exists() for k in keys):continue
        for m,c in zip(modes,counts):
            x,y=[score(k,m) for k in keys]
            c[0 if x>y else 1 if x==y else 2]+=1
        for k in keys:
            n,l=inv[k]
            page=read(OUT/k/'primary.json')
            refs={s['id']:s['action']['shot'] for s in page['shots']}
            groups=read(OUT/k/'review.json')['groups']
            hits=[g['rule'] for g in groups if g['value']<1]
            if l or hits or groups:
                print(k, l, hits,score(k,[]),score(k,[1,2]))
            def link(ref,why):
                return f'<a href="../evidence/{k}/{refs[ref]}.jpg">E{ref}</a> '+escape(why)
            cells=[escape(p['题面预览'][:45]),escape(str(n) if n else '人工通过'),
                   f'{score(k,[]):.2%} → {score(k,[1,2]):.2%} → {score(k,[1,2,3]):.2%}']
            cells.extend(f'{v} '+link(r,w) for v,w,r in page['rows'])
            cells.append('<br>'.join(str(g['value'])+' '+link(g['ref'],g['why'])+' '+escape(challenge(k,g)) for g in groups) or '无新增提案')
            rows.append('<tr>'+''.join('<td>'+s+'</td>' for s in cells)+'</tr>')
    print(counts)
    title='同题配对 · 清晰度与填充'
    summary='　'.join(f'{n} {a} / {b} / {c}' for n,(a,b,c) in zip(['原版','清晰度','填充','两项','两项加绘制核验'],counts))
    (OUT/'index.html').write_text(f"""<!doctype html><meta charset="utf-8"><title>{title}</title>
    <style>body{{font:15px/1.6 system-ui;margin:3%;color:#133550}}td,th{{padding:10px;border-bottom:1px solid #ccc}}th{{position:sticky;top:0;background:#143853;color:white}}tr:nth-child(even){{background:#eef6f6}}a{{color:teal}}</style>
    <h1>{title}</h1><p>每组通过页在前。按通过页更高 / 平局 / 未通过页更高统计。{summary}</p>
    <p>复用原始八项复核分。清晰度并入主图，填充并入蜡烛，项内取低分。点击 E 编号看截图。<a href="audit.csv">原备注筛查</a></p>
    <p>{escape(' '.join(RULES.values()))}</p>
    <table><tr><th>题面</th><th>人工记录</th><th>原分 → 两项 → 绘制核验</th><th>清晰度初判</th><th>填充初判</th><th>新增复核</th></tr>{''.join(rows)}</table>""")

if __name__=='__main__':
    report()
