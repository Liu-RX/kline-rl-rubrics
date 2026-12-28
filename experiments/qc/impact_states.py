"""Cross-state checks using the rendered chart and the visible quote readout."""
from datetime import date
import re

DATE=re.compile(r'(?<!\d)(20\d\d)[-./年](\d{1,2})[-./月](\d{1,2})')

def quote(page):
    lines=page.evaluate("""()=>[...document.querySelectorAll('body *')].filter(e=>{
      let s=getComputedStyle(e),r=e.getBoundingClientRect();
      return ['fixed','absolute'].includes(s.position)&&s.visibility==='visible'&&+s.opacity>.5
         && r.width>35&&r.height>20&&r.height<480&&r.right>0&&r.bottom>0
         &&r.x<innerWidth&&r.y<innerHeight&&/开|收|高|低/.test(e.innerText)
    }).map(e=>e.innerText).filter(s=>s.length<550)""")
    dates=set()
    for line in lines:
        for m in DATE.findall(line):
            try:dates.add(date(*map(int,m)).isoformat())
            except ValueError:pass
    return dict(day=next(iter(dates)) if len(dates)==1 else None,detail=min(lines,key=len,default='')[:300])

def check(page,query,dest):
    result=dict(findings=[],coverage={},evidence=[])
    mouse=page.mouse
    def photo(name):
        page.screenshot(path=str(dest/(name+'.jpg')),quality=82)
        result['evidence'].append(name+'.jpg')
    def state():
        return page.evaluate("""()=>{
         const c=[...document.querySelectorAll('canvas,svg')].filter(el=>el.getBoundingClientRect().right>0&&el.getBoundingClientRect().left<innerWidth&&el.getBoundingClientRect().bottom+scrollY>0).filter(c=>c.clientWidth>300&&c.clientHeight>150)
             .sort((a,b)=>b.clientWidth*b.clientHeight-a.clientWidth*a.clientHeight)[0];
         if(!c)return null;
         const {x,y,w,h,bars,series,dates,ticks,bodyCount}=chartRead(c);
         return {x,y,w,h,bars:bars.length,series:series.length,bodyCount,dates:dates.slice(0,24),ticks}
        }""")
    def center(fraction):
        s=state()
        if not s:return None
        return int(s['x']+s['w']*fraction),int(s['y']+s['h']*.44)
    page.evaluate("""()=>[...document.querySelectorAll('canvas,svg')].filter(el=>el.getBoundingClientRect().right>0&&el.getBoundingClientRect().left<innerWidth&&el.getBoundingClientRect().bottom+scrollY>0).sort((a,b)=>b.clientWidth*b.clientHeight-a.clientWidth*a.clientHeight)[0]?.scrollIntoView({block:'center',behavior:'instant'})""")
    page.wait_for_timeout(420)
    initial=state()
    if not initial:return result
    result['coverage']['initial']=initial
    x,y=center(.33)
    mouse.move(x,y)
    page.wait_for_timeout(240)
    start=quote(page)
    for _ in range(4):
        mouse.wheel(0,-350)
        page.wait_for_timeout(150)
    page.wait_for_timeout(2100)
    at=quote(page)
    screen=state()
    if at['day']:
        photo('stationary')
        # A fixed quote panel can preserve a selection independently of the pointer.
        result['coverage']['nearPointer']=page.evaluate("""([x,y])=>
          [...document.querySelectorAll('body *')].some(e=>{
            const b=e.getBoundingClientRect(),s=getComputedStyle(e);
            return ['fixed','absolute'].includes(s.position)&&b.width>35&&b.height>20&&b.height<480
              &&s.visibility!=='hidden'&&+s.opacity>.5&&b.left-90<x&&b.right+90>x
              &&b.top-90<y&&b.bottom+90>y&&/开|收|高|低/.test(e.innerText)
              &&/20[0-9]{2}[-./年]/.test(e.innerText)&&e.innerText.length<550
          })""",[x,y])
    def refresh():
        mouse.move(x+1,y)
        mouse.move(x,y)
        page.wait_for_timeout(550)
        return quote(page)
    after=refresh()
    result['coverage']['pointer']=[start,at,after]
    if at['day'] and after['day'] and at['day']!=after['day']:
        photo('refreshed')
        again=refresh()
        delta=abs((date.fromisoformat(at['day'])-date.fromisoformat(after['day'])).days)
        changed=screen['dates']!=initial['dates'] or screen['bars']!=initial['bars'] or screen['series']!=initial['series']
        if changed and again['day']==after['day'] and delta>=7:
            result['findings'].append(dict(code='stale',level='S1',
                why=f"滚轮停止超过两秒，悬停显示 {at['day']}。同一点 ({x},{y}) 重新触发两次均为 {after['day']}，相差 {delta} 天。"))
        else:result['coverage']['pointerReview']=True
    # Start a separate sequence, with the cursor centered on the main plot.
    mouse.move(1,1)
    page.reload()
    page.wait_for_timeout(320)
    page.evaluate("""()=>[...document.querySelectorAll('canvas,svg')].filter(el=>el.getBoundingClientRect().right>0&&el.getBoundingClientRect().left<innerWidth&&el.getBoundingClientRect().bottom+scrollY>0).sort((a,b)=>b.clientWidth*b.clientHeight-a.clientWidth*a.clientHeight)[0]?.scrollIntoView({block:'center',behavior:'instant'})""")
    history=[]
    result['coverage']['stress']=history
    def vanished(s):
        return s and max(initial['bars'],initial['series'])>=8 and initial['bodyCount']>=8 and s['bars']<2 and s['bodyCount']==0
    for i in range(10):
        point=center(.5)
        if not point:break
        mouse.move(*point)
        mouse.wheel(0,-200)
        page.wait_for_timeout(130)
        if i in (1,4,7,9):
            mouse.move(1,1)
            page.wait_for_timeout(260)
            s=state()
            history.append(dict(step=i+1,state=s))
            if vanished(s):
                page.wait_for_timeout(600)
                if vanished(state()):
                    photo('emptyZoom')
                    result['findings'].append(dict(code='empty',level='S0',why=f'连续滚轮 {i+1} 次，停止后可见蜡烛实体和量柱均消失。日期标签仍有 {len(s["dates"])} 个。'))
                    break
    return result
