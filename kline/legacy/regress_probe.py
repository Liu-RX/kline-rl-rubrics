"""State-isolated browser regression. Never mix a recovered hover with the initial one."""
from kline.legacy.render_probe import *
from kline.scoring.collect_kline_evidence import hover_reading
import re

OUT=ROOT/'evaluation/regression'
EXTRA="""if(name==='lineTo'&&this.__point&&this.__point[1]===y&&Math.abs(x-this.__point[0])<44)
 g.boxes.push([(x+this.__point[0])/2,y,y,this.strokeStyle,Math.abs(x-this.__point[0])]);
 """
LABEL="""()=>{let ctx=CanvasRenderingContext2D.prototype,old=ctx.fillText;
ctx.fillText=function(t,...a){if(/undefined|NaN/.test(t))(window.badLabels??=[]).push(t);return old.call(this,t,...a)}}"""
READ="""()=>['#tip,#tooltip,.tip','.detail,#detail'].map(s=>Array.from(document.querySelectorAll(s)).filter(x=>x.getClientRects().length).map(x=>x.innerText).join(' ').slice(0,350))"""


def probe(q):
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='msedge')
        for r in q['runs']:
            tid=r['run_id']
            ws=DATA/'tasks'/tid/'workspace'
            p=b.new_page(offline=True,viewport=dict(width=1280,height=1400))
            p.route('**/*',lambda a:a.continue_() if a.request.url.startswith(ws.as_uri()+'/') else a.abort())
            p.add_init_script('('+TRACE.replace("if(name==='lineTo'&&",EXTRA+"if(name==='lineTo'&&")+')()')
            p.add_init_script('('+LABEL+')()')
            p.add_init_script('('+CANVAS_AUDIT+')()')
            errors=[]
            p.on('pageerror',lambda e:errors.append(str(e)[:130]))
            p.goto((ws/r['pages'][0]).as_uri())
            p.wait_for_timeout(420)
            record=dict(plots=p.evaluate(GET),labels=p.evaluate('()=>[...new Set(window.badLabels||[])]'),states={})
            def chart():
                el=p.evaluate_handle("()=>[...document.querySelectorAll('canvas,svg')].filter(x=>x.clientWidth>300).sort((a,b)=>b.clientHeight-a.clientHeight)[0]").as_element()
                el.scroll_into_view_if_needed(timeout=2000)
                return el,el.bounding_box()
            el,box=chart()
            def move():
                p.mouse.move(box['x']+.28*box['width'],box['y']+.32*box['height'])
            def step(k,action):
                errors.clear()
                action()
                p.wait_for_timeout(180)
                tip,detail=p.evaluate(READ)
                record['states'][k]=dict(tip=tip,detail=detail,errors=errors.copy(),reading=hover_reading(p,el)[0][:1])
            step('initial',move)
            if '周' in q['query'] and '周视图' in q['query']:
                p.get_by_role('button',name='周线',exact=True).or_(p.get_by_role('tab',name='周线',exact=True)).first.click(timeout=2000)
                p.wait_for_timeout(200)
                el,box=chart()
                step('weekly',move)
                record['weekly']=p.evaluate(GET)
            for j in range(5):step('wheel'+str(j+1),lambda:p.mouse.wheel(0,-120))
            if 'weekly' in record:
                p.screenshot(path=OUT/'shots'/(tid+'.png'))
            step('pan',lambda:drag(p,box,.75,.4))
            step('return',move)
            save(OUT/'raw'/(tid+'.json'),record)
            p.close()
        b.close()


if __name__=='__main__':
    with ThreadPoolExecutor(5) as pool:list(pool.map(probe,[q for q in held() if len(sys.argv)==1 or q['id'] in sys.argv]))
