"""Additional state-specific frames for ordinary visual review. Never score a control."""
import hashlib,re,json
from pathlib import Path
from playwright.sync_api import sync_playwright,Error
from kline.scoring.collect_kline_evidence import CANVAS_AUDIT
from kline.scoring.kline_qc_evidence import CHART_TEXT,DATE_LABEL,clipped_dates
from .impact_controls import SELECTOR,DAYS
from .chart_runtime import offline
from .browser_budget import limited
from kline.scoring.atomic import save,read

PERIOD={'全部':100000,'全量':100000,'全部数据':100000,'近半年':180,'半年':180,'近一年':365,'一年':365,'近一月':30,'近三月':90,'近1月':30,'近3月':90,'近6月':180}
def span(label):
    s=re.sub(r'[↺\s]','',label)
    if re.fullmatch('全部(?:[（(]?\\d+日[）)]?)?',s):return 100000
    m=DAYS.fullmatch(s)
    return int(m[1]) if m else PERIOD.get(s)
def sequence(controls):
    groups={}
    for c in controls:
        n=span(c['label'])
        if n:groups.setdefault(c['card'],{}).setdefault(n,[]).append(c)
    for card,group in groups.items():
        if len(group)<2 or any(len(v)!=1 for v in group.values()):
            yield card,[];continue
        yield card,[(state,group[n][0]) for state,n in [('short',min(group)),('all' if max(group)==100000 else 'long',max(group))]]
def browser(pw,page,details=False):
    b=pw.chromium.launch()
    p=b.new_page(viewport={'width':1440,'height':900},offline=True,service_workers='block')
    path=Path(page).resolve()
    p.route('**/*',lambda r:r.continue_() if r.request.url==path.as_uri() else offline(r))
    p.add_init_script('('+CANVAS_AUDIT+')()')
    if details:p.add_init_script('window.__qcDetails=true')
    p.add_init_script(path=Path(__file__).with_name('paint.js'))
    p.set_default_timeout(3500)
    p.goto(path.as_uri(),timeout=15000)
    p.wait_for_timeout(580)
    return b,p

CONTROLS="""els=>els.map((e,i)=>{
 let a=e.parentElement;
 while(a&&!a.querySelector('canvas,svg'))a=a.parentElement;
 let cards=a?[...a.querySelectorAll('canvas,svg')].filter(c=>c.clientWidth>210):[];
 return {index:i,label:(e.innerText ?? '').trim(),card:a?[...document.querySelectorAll('*')].indexOf(a):-1,
 visible:!!e.getClientRects().length&&getComputedStyle(e).visibility==='visible',charts:cards.length}
}).filter(x=>x.visible)"""
ACTIVE="""e=>e.matches('[aria-selected=true],[aria-pressed=true],[aria-checked=true],:disabled,.active,.selected,.on,.is-active')"""
def state(page,folder,name):
    charts=page.evaluate(CHART_TEXT)
    traces=page.evaluate('window.__qcGeometry()')
    dates=[[a[0] for a in sorted(c['texts'],key=lambda a:a[1]) if DATE_LABEL.fullmatch(a[0])] for c in charts]
    counts=[len(set(t[1][0][0] for t in ops if t[0] in ('rect','outline') and len(t[1])>=2 and 0<abs(t[1][0][0]-t[1][1][0])<=40)) for ops in traces]
    shot=page.screenshot(path=folder/(name+'.jpg'),quality=92)
    save(folder/(name+'.json'),traces)
    return dict(shot=name,dates=[[v[0],v[-1]] if v else [] for v in dates],columns=counts,sha=hashlib.sha256(shot).hexdigest(),charts=charts)

@limited
def capture_ranges(path,folder):
    folder.mkdir(parents=True,exist_ok=True)
    result=dict(states=[],hints=[],status='not_applicable')
    with sync_playwright() as pw:
        b,p=browser(pw,path)
        controls=p.locator(SELECTOR)
        groups=list(sequence(controls.evaluate_all(CONTROLS)))
        for j,(card,choices) in enumerate(groups):
            if not choices or card<0:
                result['states'].append(dict(card=card,status='ambiguous'));continue
            if j:p.reload();p.wait_for_timeout(550)
            prev=None
            for tag,c in choices:
                btn=controls.nth(c['index'])
                if not btn.is_visible() or btn.inner_text().strip()!=c['label']:
                    result['states'].append(dict(card=card,status='missing'));continue
                btn.scroll_into_view_if_needed()
                if prev is None:prev=state(p,folder,f'range_{j}_before')
                event=dict(card=card,action=tag,label=c['label'],before=prev['shot'],selectedBefore=btn.evaluate(ACTIVE))
                result['states'].append(event)
                if not btn.is_enabled():event['status']='disabled';continue
                try:btn.click(timeout=1550)
                except Error:event['status']='timeout';continue
                p.mouse.move(1,1)
                p.wait_for_timeout(580)
                now=state(p,folder,f'range_{j}_{tag}')
                changed=any(now[key]!=prev[key] and any(now[key]) and any(prev[key]) for key in ('dates','columns'))
                event.update(shot=now['shot'],selected=btn.evaluate(ACTIVE),status='changed' if changed else 'unverified',
                             dateBefore=prev['dates'],dateAfter=now['dates'],columnsBefore=prev['columns'],columnsAfter=now['columns'],
                             imageChanged=prev['sha']!=now['sha'])
                if changed:
                    for idx,chart in enumerate(now['charts']):
                        for a in clipped_dates([chart]):
                            x,y,r,d=a['box'];l,_,right,_=a['chart']
                            if l<0 or right>1440 or y<0 or d>900:continue
                            result['hints'].append(dict(a,region=a['box'],shot=now['shot'],owner='E',card=idx,
                                action=c['label'],edge='left' if x<l else 'right'))
                prev=now
        b.close()
    if result['states']:result['status']='observed'
    save(folder/'ranges.json',result)
    return result

def range_frames(folder,events):
    """Pair one physical frame with its exact action and distinct edge witnesses."""
    data=read(folder/'ranges.json')
    for s in data['states']:
        if s['status']!='changed':continue
        shot=s['shot']
        if not re.fullmatch(r'range_\d+_(?:short|all|long)',shot):raise ValueError('invalid state')
        best={}
        for h in data['hints']:
            if h['shot']!=shot:continue
            key=h['card'],h['edge'],h['text']
            if key not in best or h['pixels']>best[key]['pixels']:best[key]=h
        if not best:continue
        events.append(dict(id=max((a['id'] for a in events),default=0)+1,
            call=dict(tool='frame',**s),result=dict(image=shot+'.jpg',review_only=list(best.values()))))
