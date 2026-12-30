"""Observe native drawing primitives on the actual chart before pointer input."""
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright
from kline.legacy.p0_market import DATA,ROOT,queries,read,save
from kline.scoring.collect_kline_evidence import hover_samples, CANVAS_AUDIT,drag
import sys
BASE=ROOT/'evaluation/render'
TRACE="""()=>{
const p=CanvasRenderingContext2D.prototype;
for(const name of ['beginPath','moveTo','lineTo','fillRect','strokeRect','rect','clearRect','stroke']){
 const orig=p[name];p[name]=function(...a){
 const result=orig.apply(this,a), c=this.canvas, m=this.getTransform();
 const x=a[0]*m.a+m.e,y=a[1]*m.d+m.f,w=a[2]*m.a,h=a[3]*m.d;
 const g=c.__g??={lines:[],boxes:[]};
 if(name==='clearRect'&&w>=c.width*.85&&h>=c.height*.85)c.__g={lines:[],boxes:[]};
 if(name==='beginPath') {this.__lines=[];this.__point=null}
 if(name==='stroke')g.lines.push(...(this.__lines||[]));
 if(name==='lineTo'&&this.__point&&Math.abs(x-this.__point[0])<.01)
 (this.__lines??=[]).push([x,this.__point[1],y,this.strokeStyle]);
 if(name==='moveTo'||name==='lineTo')this.__point=[x,y];
 if(['fillRect','strokeRect','rect'].includes(name)&&w>0&&w<c.width/4)
 g.boxes.push([x+w/2,y,y+h,name==='strokeRect'?this.strokeStyle:this.fillStyle,w]);
 return result}
}
}"""
GET="""()=>[...document.querySelectorAll('canvas,svg')].filter(c=>c.clientWidth>200&&c.clientHeight>75).map(c=>{
if(c.tagName==='CANVAS')return {width:c.width,height:c.height,...c.__g};
const list=s=>[...c.querySelectorAll(s)],v=(e,n)=>+e.getAttribute(n);
return {width:c.viewBox.baseVal.width,height:c.viewBox.baseVal.height,
lines:list('line').filter(e=>v(e,'x1')===v(e,'x2')).map(e=>[v(e,'x1'),v(e,'y1'),v(e,'y2'),e.getAttribute('stroke')]),
boxes:list('rect').map(e=>[v(e,'x')+v(e,'width')/2,v(e,'y'),v(e,'y')+v(e,'height'),e.getAttribute('fill'),v(e,'width')])}
})"""


def held():
    for path in sorted((ROOT/'evaluation/holdout_qc_iteration/release_held_out/scores_verified').glob('kline*.json')):
        runs=[]
        for w in sorted((DATA/'tasks').glob(path.stem+'__r*/workspace')):
            files=read(w/'delivery.json')['files']
            runs.append(dict(run_id=w.parent.name,files=files,pages=[s for s in files if s.endswith('.html')]))
        assert len(runs)==5
        yield dict(id=path.stem,runs=runs,query=(w/'task.txt').read_text('utf8'))


def capture(q):
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='msedge')
        for r in q['runs']:
            t=r['run_id']
            ws=DATA/'tasks'/t/'workspace'
            p=b.new_page(offline=True,viewport=dict(width=1440,height=900))
            p.route('**/*',lambda a:a.continue_() if a.request.url.startswith(ws.as_uri()+'/') else a.abort())
            p.add_init_script('('+TRACE+')()')
            p.add_init_script('('+CANVAS_AUDIT+')()')
            errors=[]
            p.on('pageerror',lambda e:errors.append(str(e)[:140]))
            p.goto((ws/r['pages'][0]).as_uri())
            p.wait_for_timeout(400)
            obj=dict(plots=p.evaluate(GET),errors=errors)
            if 'held' in sys.argv:
                obj['text']=p.locator('body').inner_text()[:2200]
                p.screenshot(path=BASE/'shots'/(t+'.png'))
                obj['actions']={}
                for mode in ['initial','zoom','pan','周线','BAC']:
                    try:
                        if mode in ('周线','BAC'):
                            if mode=='BAC' and q['id']!='kline_10' or mode=='周线' and not q['id'].endswith('K05'):continue
                            p.reload()
                            p.wait_for_timeout(400)
                            import re
                            ctl=p.locator('button[data-sym="BAC"],button[data-mode="BAC"],button[data-code="BAC.N"]').first if mode=='BAC' else p.get_by_text(re.compile('^'+mode)).filter(visible=True).first
                            if not ctl.count():continue
                            ctl.click(timeout=1200)
                            p.wait_for_timeout(300)
                            obj[mode]=p.evaluate(GET)
                        el=p.evaluate_handle("()=>[...document.querySelectorAll('canvas,svg')].filter(x=>x.clientWidth>300).sort((a,b)=>b.clientHeight-a.clientHeight)[0]").as_element()
                        if not el:continue
                        el.scroll_into_view_if_needed(timeout=1500)
                        box=el.bounding_box()
                        if mode=='zoom':
                            p.mouse.move(box['x']+box['width']/2,box['y']+box['height']/3)
                            p.mouse.wheel(0,-600)
                        if mode=='pan':drag(p,box,.8,.3)
                        p.wait_for_timeout(200)
                        obj['actions'][mode]=hover_samples(p,el,box)[0]
                        p.screenshot(path=BASE/'shots'/(t+mode+'.png'))
                    except Exception as e:obj['actions'][mode]=str(e)[:100]
            save(BASE/'draw'/(t+'.json'),obj)
            p.close()
        b.close()


if __name__=='__main__':
    with ThreadPoolExecutor(5) as pool:list(pool.map(capture,held() if 'held' in sys.argv else queries()))
