"""Offline meeting board from the 2026-12-28 frozen review, no inference."""
from pathlib import Path
from base64 import b64encode
import html,json
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[2]
D=ROOT/'evaluation/v2/qc/crossover/sealed50'
OUT=ROOT.parent/'K线评测周报'
read=lambda name: json.loads((D/name).read_text())
enc=lambda p:b64encode(p.read_bytes()).decode()
pages=read('report.json')['pages']
manifest=read('pages.json')
data={}
for p in pages:
    k=p['k']
    src=Path(manifest[k]['path'])
    data[k]=dict(q=p['query'],doc=enc(src),score=round(p['score']*100,2),
        base=round(p['uncapped']*100,2),cap=int(p['cap']*100),sev=p['severity'],
        rules=[{i:a[i] for i in ('id','item','level','actual','review','points','why','original','group') if i in a} for a in p['ledger']],
        refs=p['refs']+p['extra'],confirmed=p['confirmed'])
assert len(data)==50 and sum(len(r['rules'])-9 for r in data.values())==688
cases=[
('b6894dda1d','50ETF','510050','悬停后，整张行情图消失','核心功能失效','主图不可用，或核心金融计算、标的、方向出现重大错误。','把鼠标移入主图。提示框仍在更新，但蜡烛与成交量柱同时消失，用户无法对照当日走势。','A09 原先预标 S1，复核按实际影响升为 S0。该项扣 11.11 分，另两项共扣约 2.47 分。专项未确认消图，50 分上限没有生效。','hover','悬停后','初始画面','移入主图后观察量价图','S0 被识别，仍得 86.42 分'),
('6f0bc8ddc4','科沃斯','603486','浮窗挡住连续多根成交量柱','关键信息受损','图还可以用，但操作受阻或关键读数难以辨认。典型情况包括放大后无法回看、读数滞后和持续大面积遮挡。','在底部量柱区横向移动。多个位置都出现大范围遮挡，最多挡住 20 根量柱中的 7 根。','专项检查确认遮挡。相关的图层问题合并计分，基础分 94.44 分，S1 上限生效后为 80 分。','volL','左侧悬停','右侧悬停','将鼠标移到量柱区左右两侧','专项确认，按 S1 封顶'),
('79a852ba78','中科飞测','688361','现价标签压住一档纵轴刻度','局部可读性受损','局部排版或次要说明存在缺陷，其他读数仍可帮助理解主要走势。单纯的样式偏好无需扣分。','看右侧价格轴。黄色 259.33 标签覆盖 250.00 刻度的一部分，其余价格刻度和走势仍可辨认。','R18 记为局部损失，扣 1.01 分。另有三项 S2 扣分，全页共扣 4.04 分，不触发封顶。','E3','默认视图','右轴放大','查看右侧 259.33 附近的价格刻度','按实际损失扣分，不封顶')]
imgs={}
for i,c in enumerate(cases):
    k=c[0]
    p=next(p for p in pages if p['k']==k)
    files=[D/p['shots'][s] for s in (['hover','initial'] if i==0 else ['volL','volR'])] if i<2 else [D/'visual/supplement'/k/'E3.png']*2
    imgs[k]=['data:image/'+('png' if f.suffix=='.png' else 'jpeg')+';base64,'+enc(f) for f in files]
    data[k]['name']=c[1]
major=[
('702bfec61e','安集科技','180 日视图放大后向右拖，整图消失'),
('b6894dda1d','50ETF','悬停时蜡烛与量柱消失'),
('3b5722236c','首创证券','阳线实体被压到 1 像素，与影线断开'),
('a62f0d730a','节能风电','31 根阴线全部被画成红色'),
('36d99d4e01','东方明珠','拖选起止点相同，移动速度改变选区'),
('ac4e48bee5','亿联网络','浮窗大面积遮挡'),
('de689ef3ea','海南橡胶','浮窗大面积遮挡量柱'),
('6f0bc8ddc4','科沃斯','浮窗大面积遮挡量柱'),
('620e17849d','通富微电','浮窗大面积遮挡，另有读数滞后'),
('ae3ca76c5f','东鹏饮料','浮窗大面积遮挡')]
for k,n,_ in major:data[k]['name']=n
for k,v in data.items():v['name']=v.get('name',v['q'][:20])
def build():
    doc=Path(__file__).with_name('weekly_view.html').read_text()
    payload=json.dumps([cases,major,imgs,data],ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    OUT.with_suffix('.html').write_text(doc.replace('/*PAYLOAD*/',payload))
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        page=b.new_page(viewport={'width':1440,'height':900})
        page.on('pageerror',lambda ex:print(str(ex)[:160]))
        page.goto(OUT.with_suffix('.html').as_uri())
        page.emulate_media(media='print')
        page.evaluate('document.fonts.ready')
        page.wait_for_function('document.images.length>=6 && Array.from(document.images).every(i=>i.naturalWidth>0)')
        print(page.locator('.slide').evaluate_all('ss=>ss.map(s=>[s.scrollHeight,s.scrollWidth])'))
        page.pdf(path=str(OUT.with_suffix('.pdf')),print_background=True,prefer_css_page_size=True)
        b.close()
if __name__=='__main__':build()
