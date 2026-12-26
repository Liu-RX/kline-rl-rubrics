"""Read-only alignment of archival feedback with retained deductions and new probes."""
from .real50 import *
from html import escape as e
from datetime import date
from collections import Counter

FIELDS=dict(zip('CAOEIRDU','candle_text_overlap axis_text_overlap element_overlay edge_clipping interaction candle_render content_axis usability'.split()))
NAMES=dict(zip(FIELDS,'文字压图柱 坐标文字重叠 图层遮挡 边缘裁切 悬停与交互 蜡烛绘制 内容与轴范围 布局与可用性'.split()))
# Manual annotation: index in retained groups (one-based). Match phenomena across rule IDs.
MATCH={'226826b95e':{'C':1},'4a9c52a816':{'C':1},'6ef516846f':{'C':1,'E':2,'A':1},
       '97fbe6f82f':{'E':1},'f33493a266':{'C':1},'2b415f29f8':{'E':3,'U':2},
       'd157d50447':{'O':1},'a0ce70ac53':{'C':1},'e43403f28c':{'O':1}}
NEAR={'197a93a838':'AE','9f80104f84':'A','6865b53289':'E','dc8f24491a':'A'}
BASE=OUT/'diverse'
def link(path,label):
    assert (BASE/path).exists(),path
    return f'<a target="_blank" rel="noopener" href="{e(path)}">{e(label)}</a> '
def build():
    rows={x['k']:x for x in read(OUT/'items.json')}
    gold=read(OUT/'gold.json')
    metrics=Counter()
    def orig(k):
        return link('../'+rows[k]['orig'],'原始网页')+link('../eight/'+k+'/review.json','原判记录')
    def charges(k):
        return ''.join(f'<li>{e(g["why"])} {link("../eight/"+k+"/E"+str(g["ref"])+".jpg","证据")}</li>' for g in rows[k]['groups']) or '八类未保留扣分'
    def card(k,title,desc,links):
        return f'<section><h3>{e(title)}</h3><p>{e(desc)}</p>{links} {orig(k)}<details><summary>查看同页八类判罚</summary>{charges(k)}</details></section>'
    pointers=[]
    for k in rows:
        x=read(BASE/'settled'/k/'result.json')
        for key in ['wheel','resize']:
            a,b=x[key]
            if a and b:
                metrics[key]+=1
                if a!=b:
                    metrics[key+'Changed']+=1
                    gap=abs((date.fromisoformat(a)-date.fromisoformat(b)).days)
                    if gap>=7:metrics[key+'Week']+=1
                    if key=='wheel':
                        pointers.append((gap,k,a,b))
    assert len(rows)==50
    cats='';table=''
    for i,(code,name) in enumerate(FIELDS.items(),1):
        field=name+'_note'
        matches=near=n=0
        detail=''
        for k,x in gold.items():
            if field not in x['notes']:continue
            n+=1
            ix=MATCH.get(k,{}).get(code)
            partial=code in NEAR.get(k,'')
            matches+=bool(ix);near+=partial
            status='同一现象' if ix else '近似' if partial else '未对应'
            detail+=f'<details><summary>{status} · {e(x["notes"][field])} <small>{k}</small></summary>{orig(k)}{charges(k)}</details>'
        count=sum(g['rule']==i for x in rows.values() for g in x['groups'])
        print(code,n,matches,near,count)
        table+=f'<tr><td><a href="#{code}">{NAMES[code]}</a></td><td>{n}</td><td>{matches}</td><td>{near}</td><td>{count}</td></tr>'
        cats+=f'<section id="{code}"><h3>{NAMES[code]}</h3>{detail}</section>'
    def pair(k):
        return link(f'settled/{k}/wheel.jpg','滚轮后静止')+link(f'settled/{k}/wheelAfter.jpg','移回原点后')
    cards=''
    for k,n in [('d157d50447','上海谊众'),('b3cb646f62','中科环保'),('acd28510eb','大族激光')]:
        a,b=read(BASE/'settled'/k/'result.json')['wheel']
        cards+=card(k,'S1 · '+n+' / 日期冲突',f'十字线指向 {b}，浮窗为 {a}。滚轮停止两秒以上仍不一致，指针横移一像素再回到原点后显示 {b}。',pair(k))
    k='9616b7ee2b'
    cards+=card(k,'S1 · 广汽集团 / 旧行情留在新视窗','缩放后图上从 9 月下旬开始，浮窗仍为 9 月 11 日。相同位置重新触发后为 9 月 30 日。',pair(k))
    k='1cda3b4af1'
    cards+=card(k,'S1 · 滨江集团 / 周期切换错误','周线下 60日、120日、全部都显示相同的 53 周。切回日线后全部仍高亮，实际仅显示 53 天。', ''.join(link(f'controls/{k}/replay{i}.jpg',s) for i,s in [(2,'周线60日'),(3,'周线120日'),(4,'周线全部'),(5,'切回日线')])+link('controls/'+k+'/replay.json','日期与图像哈希'))
    k='2b415f29f8'
    cards+=card(k,'S1 · 北方铜业 / 复权标识冲突','4 月 23 日收盘从 13.84 切换至 13.70，前复权按钮高亮，标题仍标未复权。只确认标识冲突。',link('controls/'+k+'/replay2.jpg','切换后')+link('controls/'+k+'/replay.json','读数'))
    k='fa6776becd'
    cards+=card(k,'S1 · 兆驰股份 / 交易口径与胜率','7 笔明细为 2 赚 1 平 4 亏，按盈利笔数计算为 28.6%，页面写成 3 赚 4 亏、42.9%。曲线与表格使用信号当天，表头写成次日。未发现累计收益不一致。',link('strategy/table.jpg','交易表')+link('strategy/audit.json','复算'))
    cards+=card('f610fe7586','S2 · 贝达药业 / 派生数值','20 日均量 115679.4 手，峰值 189352 手，比均量高 63.69%，页面显示高 58%。',link('math/evidence.json','原始序列与计算'))
    changed=''.join(f'<tr><td>{e(rows[k]["q"][:15])}</td><td>{a}</td><td>{b}</td><td>{gap}</td><td>{pair(k)}</td></tr>' for gap,k,a,b in sorted(pointers,reverse=True))
    print(metrics)
    (BASE/'index.html').write_text(STYLE+f"""<h1>50 份 K 线网页 · 其他问题复核</h1><p>冻结上一轮判罚，追加浏览器操作与页面内数据复算。以下严重度为本次审查建议。新案例未在原判中找到对应扣分，不代表完整生产评测的召回率。</p>
    <a href="#coverage">八类明细</a> · <a href="#dates">同点复查</a> · <a href="../index.html">上一轮看板</a>{cards}
    <h2 id="dates">同一像素的日期会不会变？</h2><p>50 页都执行了滚轮 4 次，静置超过 2 秒，指针横移 1 像素后回到原点。{metrics['wheel']} 页两次都可解析唯一日期，其中 {len(pointers)} 页不同。差值用于筛查，仅凭日期变化不认定 S1。视窗宽度变化另测，未纳入本表。</p>
    <table><tr><th>题面</th><th>静止</th><th>回到原点</th><th>相差天数</th><th>截图</th></tr>{changed}</table>
    <h2 id="coverage">原始人工备注和八类判罚</h2><p>每个页面每个非空备注字段计一次，同一单元格多条只要至少一条对象、动作和现象一致就计入。按人工类别统计，可跨判罚类别匹配。位置或触发条件不同列为近似。末列按评测器归类独立计数。人工意见含偏好和未复现项，不能作为严重问题真值。</p>
    <table><tr><th>类别</th><th>备注</th><th>对应</th><th>近似</th><th>判罚组</th></tr>{table}</table>{cats}""")
STYLE="""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>其他问题复核</title><style>
body{max-width:1030px;margin:30px auto;padding:0 18px;color:#163646;background:#f4f7f8;font:16px/1.65 system-ui}
a{color:#006964;margin-right:10px}h3{margin:0}section,table{background:white;padding:18px;border-radius:10px;margin:14px 0}summary{cursor:pointer;color:#27526a}details{border-top:1px solid #dde8eb;margin-top:9px;padding-top:9px}small{color:#778b98}table{width:100%;text-align:left}td,th{padding:6px;border-bottom:1px solid #dae2e7}h2{margin-top:45px}</style>"""
if __name__=='__main__':build()
