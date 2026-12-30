"""Browser and financial evidence. Only formal_reward may commit deductions."""
from .chart_runtime import offline
from pathlib import Path
from statistics import median
import re
from playwright.sync_api import sync_playwright

DATE = re.compile(r'(?<!\d)20\d\d[-年./]\d{1,2}[-月./]\d{1,2}')
VOLUME = re.compile(r'(?:成交)?量[：:\s]*([\d,.]+)\s*([万亿]?)')


from .browser_budget import limited
from kline.scoring.tool_validity import geometry,evaluate_hover,supplement

def inspect(path, query, dest, ask=None, *, hover_only=False):
    dest = Path(dest)
    result = _capture(path, query, dest, ask, hover_only)
    # The overlay judge uses saved frames. Release Chromium before waiting for it.
    finish_measurements(result,dest,ask)
    return result


@limited
def _capture(path, query, dest, ask, hover_only):
    dest.mkdir(parents=True, exist_ok=True)
    result = dict(findings=[], trace=[], evidence=[], coverage={})
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport=dict(width=1440, height=960), service_workers='block')
            page.set_default_timeout(4000)
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith('file:') else offline(r))
            page.add_init_script(path=str(Path(__file__).with_suffix('.js')))
            page.goto(Path(path).resolve().as_uri())
            from kline.scoring.finance_tool import audit,load
            try:
                report=audit(load(path),query,page.locator('body').inner_text())
                result['finance']=report
                result['findings'].extend(report['findings'])
            except (OSError,ValueError,TypeError,ArithmeticError) as exc:
                result['coverage']['finance']={'error':type(exc).__name__}
            run(page, query, dest, result, Path(path).parent,hover_only=hover_only)
            from . import impact_states, impact_controls, impact_consistency
            for module in ([] if hover_only else [impact_states, impact_controls, impact_consistency]):
                name=module.__name__.split('.')[-1]
                try:
                    page.mouse.move(1,1)
                    page.reload()
                    extra=module.check(page,query,dest)
                    result['coverage'][name]=extra['coverage']
                    result['evidence'].extend(extra.get('evidence',[]))
                    for f in extra['findings']:
                        if f['code']=='empty' and any(a['code']=='pan' and '空' in a['why'] for a in result['findings']):
                            continue
                        result['findings'].append(f)
                except Exception as exc:
                    result['coverage'][name]={'error':str(exc)[:280]}
            if ask and result['coverage'].get('pan')=='待核实':
                from .impact_agent import check
                try:
                    agent=check(page,query,dest,ask,result.get('reference'))
                    result['coverage']['agent']=agent
                    result['evidence'].extend(a['frame'] for a in agent['history'])
                except Exception as exc:
                    result['coverage']['agent']=dict(status='unverified',error=type(exc).__name__)
            browser.close()
    except Exception as e:
        result['error'] = str(e)[:300]
    return result


def finish_measurements(result,dest,ask):
    coverage=result['coverage']
    check=coverage.setdefault('overlayMeasurement',dict(status={'candles':'unverified','lost':'unverified'},
                             fallback=True,reasons=['图表未定位或检测中断']))
    pan=coverage.get('pan')
    coverage['interactionMeasurement']=dict(
        pan=('endpoints' if isinstance(pan,list) else 'empty' if pan=='空白' else
             coverage.get('agent',{}).get('status','unverified') if pan is not None else 'not_run'),
        brush='response_only' if 'brush' in coverage else 'not_run')
    finance=result.get('finance',{})
    coverage['financeMeasurement']=dict(comparisons=len(finance.get('checks',[])),
        status='compared' if finance.get('checks') else 'unverified',
        reason=finance.get('skip') or ('' if finance.get('checks') else '没有可直接对账的声明'))
    if check.get('frames') and ask:
        for attempt in range(2):
            try:
                check['review']=supplement(ask,dest,check['frames'])
                break
            except Exception as exc:
                check['review']=dict(status='unverified',error=type(exc).__name__)
                if not isinstance(exc,(KeyError,TypeError,ValueError)):break


def measured_overlay(samples,check):
    affected={}
    for key,label in [('lost','量柱'),('candles','蜡烛')]:
        total = check['baseline'][key]
        if check['status'][key]!='measured':continue
        hits = [s for s in samples if s[key] is not None and s[key]>=max(2,total*.16)
                and (s[key]>=3 or s["area"]>=.08)
                and (s['area']>=.055 or s[key]>=max(3,total*.20))]
        if len({s['frac'] for s in hits})>=2:
            affected[key]=dict(label=label,maximum=max(s[key] for s in hits),total=total,
                               positions=[(s['frac'],s['row']) for s in hits])
    if affected:
        why='；'.join(f"多处悬停遮挡{v['label']}，最多 {v['maximum']}/{v['total']} 根" for v in affected.values())
    elif len({s['frac'] for s in samples if s['area']>=.30})>=2:
        why=f"多个位置浮窗遮住图面，最大占比 {max(s['area'] for s in samples):.0%}"
    else:return None
    return dict(code='overlay',level='S1',why=why,objects=affected)


def run(page, query, dest, result, folder, *, hover_only=False):
    chart = page.evaluate_handle("""()=>[...document.querySelectorAll('canvas,svg')].filter(el=>el.getBoundingClientRect().right>0&&el.getBoundingClientRect().left<innerWidth&&el.getBoundingClientRect().bottom+scrollY>0)
       .filter(c=>c.clientWidth>300&&c.clientHeight>150)
       .sort((a,b)=>b.clientWidth*b.clientHeight-a.clientWidth*a.clientHeight)[0]""")
    coverage = result['coverage']
    if not chart.as_element():
        coverage['chart'] = '未定位'
        return
    chart.evaluate("c=>c.scrollIntoView({block:'center',behavior:'instant'})")
    mouse = page.mouse

    def snap(wait=65):
        page.wait_for_timeout(wait)
        return chart.evaluate('c=>chartRead(c)')

    def photo(name):
        page.screenshot(path=str(dest/(name+'.jpg')), type='jpeg', quality=78)
        result['evidence'].append(name+'.jpg')

    def flag(code, grade, reason):
        result['findings'].append(dict(code=code, level=grade, why=reason))

    def away():
        mouse.move(1, 1)
        return snap()

    base = snap(350)
    x,y,w,h = (base[k] for k in ('x','y','w','h'))
    bars = base['bars']
    n = len(bars)
    result['columns'] = n
    photo('start')
    old = {b['text'] for b in base['boxes']}
    def axis_check(state, action):
        for b in state['boxes']:
            if b['axis'] >= max(3,state['ticks']/2):
                flag('axis','S1',f"{action}面板遮住 {b['axis']}/{state['ticks']} 个价格刻度")
                return True
        return False

    if not axis_check(base,'初始') and base['ticks']>=3:
        toggles=page.evaluate("""()=>[...document.querySelectorAll('button,[role=button],summary,h1,h2,h3,h4,h5,div,span')]
            .filter(e=>!e.closest('a,form') && e.clientHeight && e.clientHeight<80 &&
                e.innerText.length<42 && /事件|公告|图例|列表|详情|标注/.test(e.innerText)
                && (e.matches('button,summary,[role=button]')||getComputedStyle(e).cursor==='pointer'))
            .map(e=>e.getBoundingClientRect()).map(b=>[b.x+b.width/2,b.y+b.height/2])""")
        for tx,ty in toggles[:3]:
            if not (x<=tx<=x+w and y<=ty<=y+h):
                continue
            mouse.click(tx,ty)
            expanded=snap(320)
            found=axis_check(expanded,'展开后')
            if found:
                photo('panel')
            mouse.click(tx,ty)
            away()
            if found:
                break
    def drag(start, end):
        mouse.move(x+w*start,y+h*.43)
        mouse.down()
        mouse.move(x+w*end,y+h*.43,steps=9)
        mouse.up()
        return away()

    def readout(state):
        return '\n'.join([b['text'] for b in state['boxes'] if b['text'] not in old]+
                         [line for line in state['text'].splitlines() if line not in base['text'].splitlines() or (DATE.search(line) and '开' in line and '收' in line)])

    def hover(cx, row=.4, wait=70):
        mouse.move(x+cx, y+h*row)
        return snap(wait)

    samples = []
    observations = []
    for row in (.4,.82):
        for i,frac in enumerate((.22,.49,.73)):
            a = hover(w*frac,row,160)
            boxes = [b for b in a['boxes'] if b['text'] not in old]
            if not boxes:
                continue
            b = max(boxes,key=lambda b:b['area'])
            b.pop('text')
            samples.append(dict(b,row=row,frac=frac))
            observations.append(geometry(a))
            if i==1:
                photo('hover'+str(int(row*100)))
    check=coverage['overlayMeasurement']=evaluate_hover(base,samples,observations)
    result['hover'] = samples
    coverage['hover'] = len(samples)
    finding=measured_overlay(samples,check)
    if finding:
        result['findings'].append(finding)
        finding['frames']=[]
        for index,key in enumerate(finding['objects'] or ['area']):
            worst=max(samples,key=lambda s:s[key] or 0)
            hover(w*worst['frac'],worst['row'],200)
            name='peak' if not index else 'peak_'+key
            photo(name)
            finding['frames'].append(name)
    away()
    if check['fallback'] and not any(f['code']=='overlay' for f in result['findings']):
        frames={}
        for i,(fx,fy) in enumerate(((.25,.55),(.5,.72),(.75,.82))):
            hover(w*fx,fy,180)
            name=f'fallback{i}'
            photo(name)
            frames[name]=fx
        check['frames']=frames
        away()

    if hover_only:return
    if 10<=n<=80 and '量' in query:
        series=[]
        tips={}
        for cx,height in bars:
            text=readout(hover(cx,wait=22))
            for line in text.splitlines():
                if DATE.search(line) and '开' in line and '收' in line:
                    tips[DATE.search(line)[0]]=line
            m=VOLUME.search(text)
            if m and DATE.search(text):
                series.append((DATE.search(text)[0],height,float(m[1].replace(',',''))*{'万':1e4,'亿':1e8,'':1}[m[2]]))
        result['volume']=series
        if '.csv' in query.lower():
            from experiments.qc.impact_finance import reconcile
            try:
                reconcile(folder,query,base['text'],tips,result)
            except (ValueError, ArithmeticError, OSError, TypeError) as err:
                coverage['csv']=type(err).__name__
        if len(set(t[0] for t in series))==len(series)==n and min(t[2] for t in series)>0:
            def error(offset):
                ratios=[series[i][1]/series[i+offset][2] for i in range(1,n-1)]
                scale=median(ratios)
                return sum(abs(r/scale-1)<.035 for r in ratios)/(n-2)
            fit={i:round(error(i),3) for i in (-1,0,1)}
            coverage['volume']=fit
            shift=max(fit,key=fit.get)
            if fit[0]<.5 and fit[shift]>=.9:
                flag('alignment','S1',f'量柱与当日悬停量等比例吻合率 {fit[0]:.0%}，对应偏移 {shift:+} 日后 {fit[shift]:.0%}')
        away()

    if re.search('拖选|拖[动拽]选|框选',query):
        first=away()
        def pixels():
            return page.screenshot(clip=dict(x=max(0,x),y=max(0,y),width=min(w,1440-max(x,0)),height=min(h,960-max(y,0))))
        before=pixels()
        states=[]
        changed=[]
        # A result card can be created on mouseup and immediately destroyed on click.
        removed=page.evaluate_handle("""()=>{
          const hits=[];
          const observer=new MutationObserver(records=>{
            for(const rec of records)for(const e of rec.removedNodes){
              const s=e.textContent||'';
              if(e.nodeType===1&&s.length<1500&&/区间|选段|选中|选取/.test(s)
                 && (s.match(/20\d\d[-./年]\d{1,2}[-./月]\d{1,2}/g)||[]).length>=2)hits.push(s.slice(0,100))
            }
          });observer.observe(document.body,{subtree:true,childList:true});return {observer,hits}
        }""")
        discarded=[]
        modified=bool(re.search(r'Shift.{0,8}(?:框选|拖)',first['text'],re.I))
        if modified:page.keyboard.down('Shift')
        try:
            for lo,hi in ((.18,.57),(.78,.44)):
                drag(lo,hi)
                states.append(snap(250))
                changed.append(pixels()!=before)
                discarded.append(removed.evaluate('s=>s.hits.splice(0)'))
        finally:
            removed.evaluate('s=>s.observer.disconnect()')
            if modified:page.keyboard.up('Shift')
        coverage['lostSelection']=discarded
        coverage['brushPixels']=changed
        coverage['brush']=[s['text']!=first['text'] or s['dates']!=first['dates'] for s in states]
        photo('brush')
        if not any(coverage['brush']) and (not any(changed) or all(discarded)) and max(n,len(base['series']))>=6:
            flag('brush','S0','两次拖选均生成并立即移除了区间结果，松手后无可读统计' if all(discarded) else '题面要求拖选，两次反向拖选不同区间，释放后图形、日期和文本均还原')
        page.mouse.dblclick(x+w*.5,y+h*.4)
        away()

    if base['buttons'] and re.search('事件|标注|标记',query):
        for bx,by in base['buttons'][:4]:
            mouse.click(bx,by)
            opened=away()
            cards=[b['text'] for b in opened['boxes'] if b['text'] not in old and DATE.search(b['text'])]
            if not cards:
                continue
            photo('event')
            page.keyboard.press('Escape')
            after=drag(.57,.85) if bx<x+w*.5 else drag(.15,.42)
            photo('switch')
            coverage['event']=after['dates']!=opened['dates']
            if coverage['event'] and any(b['text'] in cards for b in after['boxes']):
                flag('event','S1','事件浮窗在移出、Esc 和拖选另一区间后仍显示原事件')
            break

    if not re.search('平移|拖[拽动](?!选)|左右拖',query):
        return
    coverage['pan']='待核实'
    # Keep one coordinate source throughout the gesture, even if several
    # price candles temporarily share a baseline and resemble volume bars.
    source='series' if len(base['series'])>=max(6,2*len(base['bars'])) else 'bars'
    def columns(state):
        return state[source]
    n=len(columns(base))
    def endpoints(state):
        dates=[]
        for indices in ([0,1],[-1,-2]):
            for idx in indices:
                if len(columns(state))<2:
                    return []
                cx=columns(state)[idx][0]
                tip=readout(hover(cx,wait=45))
                m=next((DATE.search(line) for line in tip.splitlines() if len(DATE.findall(line))==1),None)
                if m:
                    break
            dates.append(m[0] if m else None)
        away()
        return dates

    def wheel(step):
        mouse.move(x+w*.5,y+h*.4)
        mouse.wheel(0,step)
        page.wait_for_timeout(100)
        return away()

    reference=endpoints(base)
    for _ in range(6):
        full=wheel(280)
        if len(columns(full))<=n:
            break
        n=len(columns(full))
        reference=endpoints(full)
    if len(reference)!=2 or not all(reference) or reference[0]==reference[1]:
        return
    result['reference']=reference
    for _ in range(8):
        z=wheel(-280)
        if 4<=len(columns(z))<=n*.60:
            break
    if not 4<=len(columns(z))<=n*.8:
        return
    photo('zoom')
    current=endpoints(z)
    trace=result['trace']
    trace.append(current)
    if len(set(current))!=2 or not all(current):
        return
    stops=[]
    for i,(start,end) in enumerate([(.2,.78),(.78,.2),(.2,.78)]):
        for _ in range(12):
            from .rescue import repeated_handlers
            count=repeated_handlers(page)
            if count>=16:
                coverage['pan']='aborted: excessive event handlers'
                coverage['listenerCount']=count
                return
            state=drag(start,end)
            if not columns(state) and not state['bodyCount'] and not snap(450)['bodyCount']:
                photo('empty')
                flag('pan','S0','缩放后持续拖动导致行情图柱消失，停止后仍为空')
                coverage['pan']='空白'
                return
            nxt=endpoints(state)
            trace.append(nxt)
            if len(set(nxt))!=2 or not all(nxt):
                return
            same=current==nxt
            current=nxt
            if same:
                break
        else:
            return
        stops.append(current[i%2])
        photo('end'+str(i))
        if i==1 and stops==reference:
            break
    coverage['pan']=stops
    if len(set(map(tuple,trace)))==1:
        flag('pan','S0','已确认放大缩短可视区间，双向拖动后首末日期均不变')
    elif not spans(reference,stops):
        flag('pan','S1',f'放大后连续拖至停止，可见端点 {stops[0]} 至 {stops[1]}，原范围 {reference[0]} 至 {reference[1]}')

def spans(reference, stops):
    """An extended range is also reachable. Compare numeric dates, not strings."""
    def day(s):
        return tuple(map(int,re.findall(r'\d+',s)))
    return min(map(day,stops[::2]))<=day(reference[0]) and day(stops[1])>=day(reference[1])
