"""Per-product read-only market and browser tools. Never read a verdict."""
import hashlib,csv,io
from urllib.parse import urlsplit,unquote
from pathlib import Path
from urllib.request import url2pathname
from kline.agent.p0_agent import Workspace,DATA,OUT,ROOT,read,save
from kline.legacy.p0_market import stats
from playwright.sync_api import sync_playwright
from kline.scoring.collect_kline_evidence import CANVAS_AUDIT
from kline.scoring.kline_qc_evidence import CHART_TEXT, DOM_DATES, axis_collisions, dynamic_dates, repeated_date, SLIDER_HANDLES, clipped_dates

HOME=ROOT/'evaluation/agent'

def bounded(x,a,b):
    return max(a,min(int(x),b))

class Harness:
    def __init__(self,r,folder,q=None):
        self.t=r['run_id']
        self.w=Workspace(DATA/'tasks'/self.t/'workspace')
        self.path=self.w.paths[r['pages'][0]]
        self.folder=folder
        folder.mkdir(parents=True,exist_ok=True)
        self.images=[]
        self.log=[]
        self.pw=None
        self.page=None
        name=self.t+'.json'
        self.held=q is not None and q['id'] in {'kline_01','kline_10','kline_extra_K05','kline_extra_K06','kline_extra_K07'}
        if self.held:
            from kline.legacy.regress_check import market, SYMS,OUT as REG
            self.views={s:market(q,self.w.root,s) for s in SYMS[q['id'].split('_')[-1]]}
            self.raw=read(REG/'raw'/name)
            self.checks=read(REG/'evidence'/name)
            self.claims=read(REG/'claims'/name)
            self.proof=read(OUT.parent/'render/proof'/name)
            return
        self.market=read(OUT/'market'/name)
        self.checks=read(OUT/'checks'/name)
        self.raw=read(OUT/'browser'/name)
        if self.raw['sha256']!=hashlib.sha256(self.path.read_bytes()).hexdigest():
            raise ValueError('refresh stale browser evidence '+self.t)
        for f,h in self.market['files'].items():
            if hashlib.sha256((self.w.root/'tool_evidence'/f).read_bytes()).hexdigest()!=h:
                raise ValueError('refresh market '+f)
        p=OUT/'indicators'/name
        self.indicators=read(p) if p.exists() else []

    def close(self):
        if self.pw:
            self.pw.stop()
            self.pw=None

    def browser(self,c):
        if self.page is None:
            self.pw=sync_playwright().start()
            self.engine=self.pw.chromium.launch(channel='msedge')
            p=self.engine.new_page(offline=True,service_workers='block',viewport=dict(width=1440,height=900))
            def route(a):
                u=urlsplit(a.request.url)
                if u.scheme=='file' and not u.netloc and Path(url2pathname(u.path)).resolve() in self.w.paths.values():
                    return a.continue_()
                return a.abort()
            p.context.route('**/*',route)
            p.set_default_timeout(2600)
            p.add_init_script('('+CANVAS_AUDIT+')()')
            p.goto(self.path.as_uri(),timeout=10000)
            p.wait_for_timeout(420)
            self.page=p
        p=self.page
        action=c['tool']
        if action=='reset':p.reload()
        if 'width' in c:p.set_viewport_size(dict(width=bounded(c['width'],390,1920),height=900))
        if action=='click':p.get_by_text(str(c['text']),exact=True).first.click()
        if action=='select':p.locator('select').first.select_option(label=c['text'])
        if action=='download':
            with p.expect_download(timeout=4000) as event:
                p.get_by_text(str(c['text']),exact=True).first.click()
            file=event.value.path()
            if file.stat().st_size>2_000_000:return {'error':'下载文件过大'}
            rows=list(csv.reader(io.StringIO(file.read_text('utf-8-sig'))))
            if not rows:return {'error':'下载文件为空'}
            return dict(header=rows[0],first=rows[1:2],last=rows[-1:],n=len(rows)-1,
                        wrongWidth=sum(len(x)!=len(rows[0]) for x in rows[1:]))
        if action=='scroll':p.mouse.wheel(0,bounded(c['dy'],-4000,4000))
        if action in ('hover','zoom','drag'):
            x,y=bounded(c['x'],0,1919),bounded(c['y'],0,899)
            p.mouse.move(x,y)
            if action=='zoom':p.mouse.wheel(0,bounded(c.get('dy',-460),-1500,1500))
            if action=='drag':
                p.mouse.down()
                try:
                    p.mouse.move(bounded(c['x2'],0,1919),bounded(c['y2'],0,899),steps=15)
                    if c.get('hold'):
                        p.wait_for_timeout(350)
                        name=f'E{len(self.log)+1}.png'
                        hints=list(clipped_dates(p.evaluate(CHART_TEXT)))[:5]
                        p.screenshot(path=self.folder/name)
                        self.images.append(name)
                        self.last_hover=self.static_dates=None
                        return dict(image=name,review_only=hints,during_drag=True)
                finally:p.mouse.up()
        p.wait_for_timeout(300)
        if action in ('zoom','drag') and c.get('rest'):
            p.mouse.move(2,2)
            p.wait_for_timeout(350)
        options={}
        if 'clip' in c:
            x,y,w,h=map(int,c['clip'])
            options['clip']=dict(x=max(0,x),y=max(0,y),width=bounded(w,20,1920),height=bounded(h,20,900))
        name=f'E{len(self.log)+1}.png'
        p.screenshot(path=self.folder/name,**options)
        self.images.append(name)
        hints = []
        if action!='hover' or options:
            self.last_hover=None
            self.static_dates=None
        if action=='hover' and not options:
            current=dynamic_dates(p.evaluate(CHART_TEXT),p.evaluate(DOM_DATES))
            if getattr(self,'static_dates',None) is not None and self.last_hover:
                prev,dates=self.last_hover
                fact=repeated_date(self.static_dates,dates,current)
                if fact:hints.append(dict(fact,previous_image=prev))
            self.last_hover=(name,current)
        elif action in ('view','reset') and not options:
            self.static_dates=dynamic_dates(p.evaluate(CHART_TEXT),p.evaluate(DOM_DATES))
        if not options and (action in ('view','reset') or action in ('zoom','drag') and c.get('rest')):
            charts=p.evaluate(CHART_TEXT)
            hints=list(axis_collisions(charts))[:4]+list(clipped_dates(charts))[:4]
        return dict(image=name,review_only=hints,
                    sliders=p.evaluate(SLIDER_HANDLES)[:3] if action=='view' else [],viewport=p.viewport_size,chart=p.evaluate("""()=>[...document.querySelectorAll('canvas,svg')].filter(e=>e.clientWidth>250).slice(0,6).map(e=>{let b=e.getBoundingClientRect();return [b.x,b.y,b.width,b.height].map(Math.round)})"""),
                    text=p.locator('body').inner_text()[:680])

    def use(self,c):
        tool=c['tool']
        a=self.checks
        if tool=='calculate':
            from kline.scoring.finance_tool import tool as calculate
            return calculate(self.path,c)
        if tool=='read':return self.w.tool(c)
        if tool=='overlap':
            base=HOME.parent/'loop' if self.held else HOME
            clues=read(base/'probes'/(self.t+'.json'))
            crop=c.get('crop')
            if not crop:return clues
            if crop not in [x.get('crop') for xs in clues.values() for x in xs]:
                return {'error':'请从量测结果选择局部图'}
            name=f'E{len(self.log)+1}.png'
            (self.folder/name).write_bytes((base/'shots'/self.t/crop).read_bytes())
            self.images.append(name)
            return dict(image=name,crop=crop)
        if self.held:
            if tool=='verify':
                return dict(reference=self.proof['reference'],series=a['series'],csv=a['csv'],
                            labels=a['labels'],notes=a['notes'],alerts=self.claims['alerts'],
                            statements=self.claims['lines'][:6],stages=list(self.raw['states']))
            if tool=='market':
                start,end=c.get('start',''),c.get('end','9999')
                return {s:dict(summary=stats(v),prices=list(v.items())[:6]) for s,rows in self.views.items()
                        if (v:={d:x for d,x in rows.items() if start<=d<=end})}
            if tool=='qc':return dict(steps=a['steps'],axes=self.claims['axes'],notes=a['notes'])
            if tool=='replay':return self.raw['states'][c.get('stage','initial')]
        m=getattr(self,'market',None)
        if tool=='verify':
            diffs=[dict(stage=k,**x) for k,v in a['actions'].items() for x in v['hover'] if x.get('diff')]
            alerts=[x for x in self.indicators if x['exceeds']]
            return dict(stats=a['stats'],files=a['files'],missing=a['missing'],borrowed=len(a['borrowed']),
                        basis=m['reference'].get('basis'),factor=m['reference'].get('anchor_factor'),
                        stages=list(a['actions']),hoverErrors=diffs[:3],indicatorErrors=alerts[:6],
                        browserErrors=self.raw['states']['initial'].get('errors',[]))
        if tool=='market':
            start,end=c.get('start',''),c.get('end','9999')
            v={d:x for d,x in m['view'].items() if start<=d<=end}
            if not v:return {'error':'empty date range'}
            return dict(summary=stats(v),rows=[(d,m['rows'][d],v[d]) for d in list(v)[:6]])
        if tool=='replay':
            k=c.get('stage','initial')
            if k=='brush':return a['brush']
            return a['actions'][k]
        if tool=='qc':
            x=read(OUT.parent/'qc_audit/screen/results/items'/(self.t+'.json'))
            return str(x)[:1400]
        if tool in ('view','reset','hover','zoom','drag','scroll','click','select','download'):return self.browser(c)
        return {'error':'unknown tool'}

    def call(self,c):
        try:
            result=self.use(c)
        except Exception as e:
            result={'error':str(e)[:130]}
        from kline.scoring.tool_validity import annotate
        if isinstance(c,dict) and isinstance(result,dict):
            annotate(c,result)
        self.log.append(dict(id=len(self.log)+1,call=c,result=result))
