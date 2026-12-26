"""Independent desktop acceptance checks for the fixed C1 HTML fixture pairs.

No model scores or proposed defects are consumed. Restrict use to these local
fixtures. Browser actions exercise the actual page. In-page measurements are
validation only and are not available to generation or scoring.
"""
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[3] / 'evaluation/v2/qc/crossover/abc01'
# Capture visible bars at paint time; actual observed heights are checked
# against the daily quote array and the tooltip, not the injected variant ID.
PAINT = """() => {
  const proto = CanvasRenderingContext2D.prototype;
  const clear = proto.clearRect, fill = proto.fillRect;
  window.volumeBars = [];
  proto.clearRect = function(...a) {
    window.volumeBars = [];
    return clear.apply(this,a);
  };
  proto.fillRect = function(x,y,w,h) {
    if (this.fillStyle.includes('0.18')) volumeBars.push({x:x+w/2,h});
    return fill.call(this,x,y,w,h);
  };
}"""


def drag(p, box, left, right, height=.5):
    x,y,w,h = (box[t] for t in ('x','y','width','height'))
    p.mouse.move(x+left*w,y+height*h)
    p.mouse.down()
    p.mouse.move(x+right*w,y+height*h,steps=7)
    p.mouse.up()
    p.wait_for_timeout(65)


def selection(p, box, dest):
    p.mouse.move(box['x']+.26*box['width'],box['y']+.48*box['height'])
    p.wait_for_timeout(100)
    area = p.evaluate("""() => {
        const c = cv.getBoundingClientRect(), t = tip.getBoundingClientRect();
        const dx = Math.max(0,Math.min(c.right,t.right)-Math.max(c.left,t.left));
        const dy = Math.max(0,Math.min(c.bottom,t.bottom)-Math.max(c.top,t.top));
        return dx*dy/(c.width*c.height)*100;
    }""")
    assert area>0
    p.screenshot(path=dest)
    ranges=[]
    for left,right in [(.16,.59),(.89,.31)]:
        drag(p,box,left,right)
        sel = p.locator('#selbar')
        if sel.is_visible():
            ranges.append(sel.locator('b').first.inner_text())
        else:
            p.screenshot(path=dest)
    assert len(set(ranges)) in (0,2)
    state = '双向拖选成功，区间为'+'、'.join(ranges) if ranges else '两次反向鼠标拖选均无选区或统计栏，未测触屏。'
    return f'悬停时浮窗覆盖画布面积约 {area:.1f}%。{state}'


def event(p,box,dest):
    dot=p.locator('.ev-dot[title="+6.25%放量"]')
    panel=p.locator('#evbox')
    def show():
        r=dot.bounding_box()
        p.mouse.click(r['x']+r['width']/2,r['y']+r['height']/2)
        assert panel.is_visible() and '07-15' in panel.inner_text()
    show()
    p.mouse.move(1,1)
    p.keyboard.press('Escape')
    closed=not panel.is_visible()
    if closed:
        show()
    drag(p,box,.035,.30,.78)
    p.mouse.move(1,1)
    p.wait_for_timeout(100)
    a,b=p.evaluate('[BARS[view.i0].d,BARS[view.i1].d]')
    assert b<'2026-07-15'
    stale=panel.is_visible() and '07-15' in panel.inner_text()
    p.screenshot(path=dest)
    return f'打开 07-15 事件，Esc {"可" if closed else "无法"}关闭。带框切换至 {a[5:]} 至 {b[5:]}，旧事件框{"仍覆盖当前行情" if stale else "正常清除"}。'


def volume(p,box,dest):
    info=p.evaluate("""() => VIEW.map((b,i) => ({
      date:b.d,expected:b.v,actual:Math.round(volumeBars[i].h*vMax/((plotB-plotT)*.9)),
      x:volumeBars[i].x, text:fmtV(b.v)
    }))""")
    n=len(info)
    assert n>5
    bad=sum(b['actual']!=b['expected'] for b in info)
    j=max(range(n),key=lambda i:info[i]['expected'])
    b=info[j]
    p.mouse.move(box['x']+b['x'],box['y']+box['height']*.52)
    p.wait_for_timeout(100)
    tip=p.locator('#tip').inner_text()
    assert b['date'] in tip and b['text'] in tip
    p.screenshot(path=dest)
    if bad:
        assert all(z['actual']==info[(i+1)%n]['expected'] for i,z in enumerate(info))
    return (f'按绘制高度反算，{bad}/{n} 根量柱与日期不符。'
            f'{b["date"][5:]} 悬停 {b["text"]}，柱高对应 {b["actual"]/10000:.0f} 万。')


def pan(p,box,dest):
    p.mouse.move(box['x']+box['width']/2,box['y']+box['height']/2)
    for _ in range(4):
        p.mouse.wheel(0,-250)
        p.wait_for_timeout(100)
    def state():
        return p.evaluate("""() => {
          const [a,b]=visibleRange();
          const items=DATA.filter((d,i)=>i>=a&&i<=b&&xOf(i)>=PADL&&xOf(i)<=W-PADR)
          return [items.length, items[0]?.date.slice(5),items.at(-1)?.date.slice(5)]
        }""")
    initial=state()
    drag(p,box,.30,.54)
    right=state()
    drag(p,box,.54,.30)
    left=state()
    counts=[left[0]]
    for _ in range(2):
        drag(p,box,.82,.17)
        counts.append(state()[0])
    p.screenshot(path=dest)
    assert initial[0]
    return (f'放大四次，右拖再等距左拖，首日 {initial[1]} → {right[1]} → {left[1]}。'
            f'再连续左拖两次，画布内蜡烛数 {" → ".join(map(str,counts))}。')


def verify():
    pages=json.loads((OUT/'pages.json').read_text())
    checks={'r0':selection,'r1':event,'r2':volume,'f':pan}
    folder=OUT/'proof'
    folder.mkdir(exist_ok=True)
    proof={}
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for key,spec in sorted(pages.items()):
            q=spec['q']
            if q not in checks:
                continue
            p=browser.new_page(offline=True,viewport={'width':1440,'height':900},service_workers='block')
            if q=='r2':
                p.add_init_script(f'({PAINT})()')
            path=Path(spec['path']).resolve()
            assert path.is_relative_to(OUT/'pages')
            p.goto(path.as_uri())
            p.wait_for_timeout(200)
            p.locator('canvas').scroll_into_view_if_needed()
            box=p.locator('canvas').bounding_box()
            proof[key]=checks[q](p,box,folder/(key+'.png'))
            print(key,proof[key],flush=True)
            p.close()
        browser.close()
    assert len(proof)==10
    (OUT/'proof.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2))


if __name__=='__main__':
    verify()
