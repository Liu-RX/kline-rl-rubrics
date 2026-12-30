"""Measure signed percentage axis direction and bind daily returns to their dates."""
from kline.legacy.regress_check import *
from kline.legacy.regress_probe import sync_playwright,ThreadPoolExecutor
from kline.scoring.collect_kline_evidence import hover_reading
import sys

SCRIPT="""()=>{let p=CanvasRenderingContext2D.prototype,orig=p.fillText;
p.fillText=function(t,x,y,...rest){if(/%/.test(t))(this.canvas.__ticks??=[]).push([String(t),x,y]);return orig.call(this,t,x,y,...rest)}}"""


def batch(q):
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='msedge')
        for r in q['runs']:
            t=r['run_id']
            w=DATA/'tasks'/t/'workspace'
            p=b.new_page(offline=True,viewport=dict(width=1440,height=900))
            p.route('**/*',lambda a:a.continue_() if a.request.url.startswith(w.as_uri()+'/') else a.abort())
            p.add_init_script('('+SCRIPT+')()')
            p.goto((w/r['pages'][0]).as_uri())
            p.wait_for_timeout(420)
            axes=[]
            for labels in p.evaluate("()=>Array.from(document.querySelectorAll('canvas'),c=>c.__ticks||[])"):
                groups={}
                for label,x,y in labels:
                    if re.fullmatch(r'[+\-−]?\d+(\.\d+)?%',label.strip()):
                        groups.setdefault(round(x),{})[float(label.strip()[:-1].replace('−','-'))]=y
                for x,points in groups.items():
                    if min(points)<0 and max(points)==0:
                        axes.append(dict(x=x,ticks=points,negativeAboveZero=points[min(points)]<points[0]))
            readings={}
            if '单日涨跌幅' in q['query']:
                el=p.evaluate_handle("()=>[...document.querySelectorAll('canvas')].sort((a,b)=>b.clientHeight-a.clientHeight)[0]").as_element()
                el.scroll_into_view_if_needed()
                box=el.bounding_box()
                v=market(q,w,SYMS[q['id'].split('_')[-1]][0])
                days=sorted(v)
                for i in range(70):
                    p.mouse.move(box['x']+(i+.5)*box['width']/70,box['y']+box['height']*.33)
                    p.wait_for_timeout(38)
                    s=p.evaluate("()=>[...document.querySelectorAll('#tt,#tip,#tooltip,.tip,.tooltip')].map(e=>e.innerText).join(' ')")
                    if not s.strip():
                        s=' '.join(x[0] for x in hover_reading(p,el)[0])
                    d=re.search(r'20\d\d-\d\d-\d\d',s)
                    m=re.search(r'(?:涨跌幅?|^20\d\d-\d\d-\d\d)[：:\s▲▼]*([+−\-]?\d+(?:\.\d+)?)%',s)
                    if d and m and d[0] in days[1:]:
                        prev=days[days.index(d[0])-1]
                        expected=100*(v[d[0]]['c']/v[prev]['c']-1)
                        val=float(m[1].replace('−','-'))
                        readings[d[0]]=dict(actual=val,expected=round(expected,6),error=round(val-expected,6))
            save(OUT/'metrics'/(t+'.json'),dict(axes=axes,returns=readings))
            p.close()
        b.close()


if __name__=='__main__':
    with ThreadPoolExecutor(5) as pool:list(pool.map(batch,[q for q in held() if len(sys.argv)==1 or q['id'] in sys.argv]))
