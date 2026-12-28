"""Replay period/range and adjustment controls. Run last on a fresh Playwright page."""
import hashlib
import re
from datetime import date
from pathlib import Path

from playwright.sync_api import Error


SELECTOR = 'button,[role=button],[role=tab],[data-range],[data-period]'
DAYS = re.compile(r'(?:最近|近|全部)?(\d{1,4})(?:个?交易)?日(?:全景)?')
ADJ = re.compile(r'[前后未不]复权')
PERIOD = re.compile(r'([日周月])(?:线|[Kk]线?)')
# Observe only rendered geometry and printed labels, including redraws from JS event handlers.
WATCH = """() => {
 const proto=CanvasRenderingContext2D.prototype, orig={}, seen=new WeakMap();
 for(const name of ['fillText','clearRect','fillRect','strokeRect']){
   orig[name]=proto[name];
   proto[name]=function(...args){
     const result=orig[name].apply(this,args), c=this.canvas;
     const data=seen.get(c)||{labels:[],bodies:[]};
     const [x,y,w,h]=args, m=this.getTransform();
     if(name==='clearRect'&&w*m.a>=c.width*.95&&h*m.d>=c.height*.95) seen.delete(c);
     else {
       if(name==='fillText') data.labels.push(String(x));
       if((name==='fillRect'||name==='strokeRect')&&w>0&&w*m.a<c.width*.1&&
          (y+h/2)*m.d+m.f<c.height*.7&&h) data.bodies.push([x+w/2,y,h]);
       seen.set(c,data);
     }
     return result;
   }
 }
 return {restore:()=>Object.assign(proto,orig),read:()=>{
   const c=[...document.querySelectorAll('canvas,svg')].filter(el=>el.getBoundingClientRect().right>0&&el.getBoundingClientRect().left<innerWidth&&el.getBoundingClientRect().bottom+scrollY>0)
      .filter(c=>c.clientWidth>220&&c.clientHeight>120)
      .sort((a,b)=>b.clientWidth*b.clientHeight-a.clientWidth*a.clientHeight)[0];
   if(!c)return {labels:[],bodies:[],image:''};
   if(c.tagName==='CANVAS'){
     const data=seen.get(c)||{labels:[],bodies:[]};
     seen.delete(c);
     let image='';
     try{image=c.toDataURL()}catch{}
     return {...data,image};
   }
   return {image:c.outerHTML,labels:[...c.querySelectorAll('text')].map(e=>e.textContent),
     bodies:[...c.querySelectorAll('rect')].map(e=>e.getBoundingClientRect())
       .filter(b=>b.width>0&&b.width<c.clientWidth*.1&&b.y<c.getBoundingClientRect().top+c.clientHeight*.7)
       .map(b=>[b.x+b.width/2,b.y,b.height])};
 }};
}"""


def _span(labels):
    days = set()
    for label in labels:
        m = re.fullmatch(r'(\d{2}|20\d\d)[年/-](\d{1,2})[月/-](\d{1,2})日?', label.strip())
        if m:
            y, month, day = map(int, m.groups())
            try:
                days.add(date(y if y >= 100 else 2000+y, month, day))
            except ValueError:
                pass
    return (max(days)-min(days)).days if len(days) > 1 else 0


def _price_changed(a, b):
    # Require several candles moving vertically at the same dates. A new legend alone
    # or an unrelated layout shift is insufficient evidence of a price change.
    if not a['ticks'] or a['ticks'] != b['ticks']:
        return False
    left, right = a['bodies'], b['bodies']
    if len(left) < 5 or len(left) != len(right):
        return False
    shifts = []
    for (x,y,h),(xx,yy,hh) in zip(left,right):
        if abs(x-xx) > 1:
            return False
        shifts.append((yy+hh/2)-(y+h/2))
    return sum(abs(x) >= 1 for x in shifts) >= 3 and max(shifts)-min(shifts) >= 1


def check(page, query, dest):
    """No page-specific selectors or hidden chart state. Evidence is separate from grading."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    steps, findings, evidence = [], [], []
    coverage = {'controls': steps}
    result = dict(findings=findings, coverage=coverage, evidence=evidence)
    visible = page.locator(SELECTOR).evaluate_all("""els=>els.filter(e=>e.getClientRects().length
      &&getComputedStyle(e).visibility==='visible'&&!e.disabled).map(e=>e.innerText.trim())""")
    # Ambiguous controls across multiple panels cannot safely be paired.
    labels = {re.sub(r'\s+', '', t): t for t in visible if visible.count(t)==1}
    periods = {m[1]: t for t in labels if (m := PERIOD.fullmatch(t))}
    days = {int(m[1]): t for t in labels if (m := DAYS.fullmatch(t))}
    adj = [t for t in labels if ADJ.fullmatch(t)]
    if len(periods)<2 and len(days)<2 and len(adj)<2:
        return result
    watcher = page.evaluate_handle(WATCH)

    def press(t):
        raw = labels[t]
        btn = page.locator(SELECTOR).filter(has_text=re.compile(r'^\s*'+re.escape(raw)+r'\s*$'))
        if btn.count()!=1:
            raise ValueError('无法唯一定位 '+t)
        btn.click(timeout=1200)
        page.mouse.move(1,1)
        page.wait_for_timeout(220)
        state = watcher.evaluate('w=>w.read()')
        active = btn.evaluate("""e=>e.matches('[aria-selected=true],[aria-pressed=true],[aria-checked=true],:disabled')
            || /(^|[ _-])(active|selected|on|current|checked)($|[ _-])/i.test(e.className)""")
        title = page.locator('h1:visible,[role=heading][aria-level="1"]:visible').all_inner_texts()
        ticks = [t for t in state['labels'] if re.fullmatch(r'\d{1,4}[-年/]\d{1,2}(?:[-月/]\d{1,2}日?)?',t)]
        image = state['image']
        sig = hashlib.sha256(image.encode()).hexdigest()[:16] if image else ''
        name = f'controls_{len(steps):02d}.jpg'
        page.screenshot(path=str(dest/name), type='jpeg', quality=80, full_page=True)
        evidence.append(name)
        info = dict(action=t, active=active, chart=sig, ticks=ticks[:40],
                    title=title[0][:160] if len(title)==1 else '', screenshot=name)
        steps.append(info)
        return dict(info,bodies=state['bodies'])

    def flag(code, level, why):
        findings.append(dict(code=code, level=level, why=why))

    try:
        if len(adj)>=2:
            a,b = adj[:2]
            # Force both states to redraw even when the first button was already selected.
            press(a)
            first, second = press(b), press(a)
            for p,q in ((first,second),(second,first)):
                names = ADJ.findall(p['title'])
                if not (p['active'] and q['active'] and len(names)==1 and names[0]==q['action']):
                    continue
                if names[0].replace('不','未')==p['action'].replace('不','未'):
                    continue
                changed = _price_changed(first,second)
                coverage['adjustment_price_change'] = changed
                why = f"已选{p['action']}，主标题仍为{names[0]}。"
                why += '相同日期刻度下多根蜡烛相对位置已改变。' if changed else '未确认价格图形变化。'
                flag('adjustment_label','S1' if changed else 'S2',why)
                break

        modes = [periods[v] for v in ('日','周','月') if v in periods]
        if len(modes)<2:
            modes = [None]
        mode_steps = []
        for mode in modes:
            if mode:
                mode_steps.append(press(mode))
            if len(days)<2:
                continue
            small, large = min(days), max(days)
            a,b = press(days[small]),press(days[large])
            if not a['chart'] or a['chart']!=b['chart']:
                continue
            c = press(days[small])
            span = _span(c['ticks'] or a['ticks'])
            # Exclude limited history, holidays and sparse tick labels. Same pixels
            # alone do not imply that enough data exists for two different ranges.
            if c['chart']==a['chart'] and span>small*2 and all(x['active'] for x in (a,b,c)):
                flag('range_switch','S1',f"{mode or ''}选择{days[small]}→{days[large]}→{days[small]}，"
                     f"按钮已切换但图面完全相同，横轴可见刻度跨度至少 {span} 个自然日。")
                break
        if len(days)<2 and len(mode_steps)>=2:
            a,b = mode_steps[:2]
            if a['chart'] and a['chart']==b['chart'] and a['active'] and b['active']:
                repeat = press(a['action'])
                if repeat['chart']==a['chart'] and len(set(repeat['ticks'] or b['ticks']))>=4:
                    flag('period_switch','S1',f"{a['action']}与{b['action']}来回切换，选中状态变化但多日期图面完全一致。")
    except (Error,ValueError) as exc:
        coverage['controls_error'] = str(exc)[:200]
    finally:
        try:
            watcher.evaluate('w=>{w.restore()}')
            watcher.dispose()
        except Error:
            coverage['controls_error'] = '操作期间页面已切换'
    return result
