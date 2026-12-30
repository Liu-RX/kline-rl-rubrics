"""Independent matching after all model calls. Counts concern final deductions only."""
from .five_sample import records
from .crossover import HOME,read,save
from .overcalls import style
from kline.legacy.human_qc import RULES,ORIGINAL_RULES
from pathlib import Path
from html import escape as esc
from urllib.parse import quote
import json,os

ROOT=HOME/'five'
# Each tuple is (note, constituents, old matches, new matches).
# A positive number denotes a retained group for that constituent.
review={
'a9034421f2':('兖矿能源',[
 ('candle_text_overlap','放大时蜡烛压纵轴',[1],[2]),
 ('axis_text_overlap','18.30压右侧纵轴',[0],[0]),
 ('edge_clipping','左日期 右日期 左蜡烛 右蜡烛',[4,0,0,0],[1,0,0,0])],
 '旧版扣最新价标签压量柱，新版扣它盖住蜡烛。与 18.00 紧贴不能证明压轴。首个日期裁切只计左端。'),
'8e560f6728':('小商品城',[
 ('interaction','副图无浮窗',[0],[0])],
 '新版记录了副图十字线和数值标签，未将无独立浮窗判为缺陷。主图弹出浮窗不代表副图也有。'),
'16e1738f4f':('双 ETF',[
 ('candle_text_overlap','日期压柱 右侧蜡烛压刻度',[0,1],[0,1]),
 ('usability','量柱越界 蜡烛越界 均线越界',[0,0,0],[0,0,0]),
 ('edge_clipping','左侧量柱裁切 左侧蜡烛裁切',[0,0],[0,0])],
 '两版都扣了右侧蜡烛压刻度。新版终审第 1 组还提到侵入刻度列，未重复计为独立的越界扣分。两版都没有确认均线越界。'),
'29892a121c':('川能动力',[
 ('candle_text_overlap','缩到最小时右侧数据标签压蜡烛',[0],[0])],
 '扣分对象为默认展开的事件面板，未证实人工指定的最小缩放状态和数据标签。'),
'c033c0efd8':('山西汾酒',[
 ('axis_text_overlap','成交量压日期',[0],[0]),
 ('edge_clipping','左蜡烛 右蜡烛',[0,0],[0,0]),
 ('candle_render','红蜡烛空心',[0],[0])],
 '截图可见空心阳线，模型只核验了配色。另有自由备注“向左拖至完全看不见”，两版都没扣。')
}
def link(path,title):
    assert path.is_file()
    return f'<a href="{quote(os.path.relpath(path,ROOT))}" target="_blank" rel="noopener">{esc(title)}</a>'

def render():
    pages=read(ROOT/'pages.json')
    blocks=[]
    counts=[[0,0,0],[0,0,0]]
    n=m=0
    for key,r in records():
        name,checks,note=review[key]
        feedback=json.loads(r['artifact'])
        assert {k[:-5] for k,v in feedback.items() if k.endswith('_note') and v}=={c[0] for c in checks}
        results=[]
        for mode,rules in [('old',ORIGINAL_RULES),('new',RULES)]:
            d=read(ROOT/mode/'results'/f'{key}.json')
            assert d['mandatory']['rules']==rules and len(d['mandatory']['rows'])==8
            results.append(d)
        assert results[0]['shots']==results[1]['shots'] and results[0]['objective']==results[1]['objective']
        table=''
        for field,parts,*both in checks:
            n+=1
            m+=len(both[0])
            table+='<tr><td>'+esc(feedback[field+'_note'])+'</td>'
            for j,refs in enumerate(both):
                groups=results[j]['groups']
                assert len(refs)==len(parts.split()) and all(not i or groups[i-1]['value']<1 for i in refs)
                counts[j][0]+=all(refs)
                counts[j][1]+=any(refs) and not all(refs)
                counts[j][2]+=sum(bool(i) for i in refs)
                label='完整' if all(refs) else '部分' if any(refs) else '未命中'
                table+='<td>'+label+' '+'、'.join(f'{s} #{i}' for s,i in zip(parts.split(),refs) if i)+'</td>'
            table+='</tr>'
        page=pages[key]
        panels=''
        for d,mode,label in zip(results,['old','new'],['原版','新版']):
            base=ROOT/mode
            def shot(i):
                return link(next((base/'supplement'/key).glob(f'E{i}.*')),f'E{i}')
            items=''.join(f'<p>#{i}　{shot(g["ref"])}　{esc(g["why"])}</p>' for i,g in enumerate(d['groups'],1) if g['value']<1)
            answers=''.join(f'<p>{code} · {val}　{shot(ref)}　{esc(why)}</p>' for code,(val,why,ref) in zip(d['mandatory']['rules'],d['mandatory']['rows']))
            obj=''.join(f'<p>客观项　{esc(row[1])}</p>' for row in d['objective'] if row[0]<1)
            panels+=f"""<details><summary>{label} · 总分 {d['score']:.2%} · 视觉 {d['visual']:.2%}</summary>
            {link(base/'rules'/f'{key}.json','规则')}　{link(base/'results'/f'{key}.json','原始判分')} {obj}
            {items or '<p>无视觉扣分</p>'}<details><summary>八类初审与截图</summary>{answers}</details></details>"""
        blocks.append(f"""<article><h2>{name}　{link(Path(page['path']),'打开产物')}</h2><p>{esc(page['query'])}</p>
        <section><table><tr><th>人工原备注</th><th>原版</th><th>新版</th></tr>{table}</table></section><p>{note}</p>{panels}</article>""")
    stats=''.join(f'<p>{label}　完整 {a}/{n} · 部分 {b}/{n} · 拆开后命中 {c}/{m}</p>' for label,(a,b,c) in zip(['原版','新版'],counts))
    print(n,m,counts)
    save(ROOT/'metrics.json',dict(notes=n,atoms=m,counts=counts))
    (ROOT/'index.html').write_text(style+f"""<header><h1>新抽 5 份产物 · 同证据对照</h1>{stats}
    固定种子 20261226，从 143 份符合条件的人工未通过单页中抽取。两版共享题面规则、客观判分与视觉证据，各自运行八类必答与复核。仅实际扣分计入，组号包含被驳回组。
    <p>完整要求一条分类反馈的所有对象都命中。拆开后按对象和左右端分别计，每个现象只计一次。自由备注另列。样本不含人工通过对照。</p>{link(HOME/'eight/overcalls.html','回看上轮误扣样例')}</header>"""+''.join(blocks)+'</html>')

if __name__=='__main__':render()
