"""Bind canvas text bounding rectangles to candle bodies at native resolution."""
from kline.legacy.loop_rules import LOOP,held,ThreadPoolExecutor,save,read
from kline.legacy.regress_probe import EXTRA,TRACE,GET,sync_playwright,DATA
from kline.legacy.render_check import candles
import sys,math
INSTRUMENT="""()=>{
const p=CanvasRenderingContext2D.prototype,F=p.fillText,C=p.clearRect;
p.clearRect=function(...a){if(a[2]*this.getTransform().a>=this.canvas.width*.9&&a[3]*this.getTransform().d>=this.canvas.height*.8)this.canvas.labels=[];return C.apply(this,a)};
p.fillText=function(t,x,y,...rest){
const m=this.getTransform(),d=this.measureText(t);
if(!m.b&&!m.c&&String(t).trim())(this.canvas.labels??=[]).push([String(t).slice(0,110),
 (x-d.actualBoundingBoxLeft)*m.a+m.e,(y-d.actualBoundingBoxAscent)*m.d+m.f,
 (x+d.actualBoundingBoxRight)*m.a+m.e,(y+d.actualBoundingBoxDescent)*m.d+m.f]);
return F.call(this,t,x,y,...rest)}
}"""


def overlaps(p):
    bars=candles(p)
    hits=[]
    for text,l,u,r,b in p['labels']:
        if not all(math.isfinite(z) for z in (l,u,r,b)) or r-l<7:continue
        body=wick=0
        for x,hi,lo,y,z,c,w in bars:
            # A rectangular intersection is a candidate, never an automatic penalty.
            if min(r,x+w/2)-max(l,x-w/2)>1 and min(b,z)-max(u,y)>1:body+=1
            elif l<=x<=r and min(b,lo)-max(u,hi)>1:wick+=1
        if body+wick:
            hits.append(dict(text=text,box=[l,u,r,b],body=body,wick=wick))
    return sorted(hits,key=lambda h:-(3*h['body']+h['wick']))


def batch(q,root=LOOP):
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='msedge')
        for r in q['runs']:
            tid=r['run_id']
            w=DATA/'tasks'/tid/'workspace'
            folder=root/'shots'/tid
            folder.mkdir(parents=True,exist_ok=True)
            p=b.new_page(offline=True,viewport=dict(width=1440,height=900))
            p.route('**/*',lambda a:a.continue_() if a.request.url.startswith(w.as_uri()+'/') else a.abort())
            p.add_init_script('('+TRACE.replace("if(name==='lineTo'&&",EXTRA+"if(name==='lineTo'&&")+')()')
            p.add_init_script('('+INSTRUMENT+')()')
            p.goto((w/r['pages'][0]).as_uri())
            p.wait_for_timeout(550)
            records={}
            for state in ['default','zoom']:
                if state=='zoom':
                    p.mouse.move(left+width*.5,top+height*.4)
                    p.mouse.wheel(0,-550)
                    p.wait_for_timeout(250)
                    p.mouse.move(1,1)
                    p.wait_for_timeout(400)
                plots=p.evaluate(GET)
                boxes=p.evaluate("""()=>[...document.querySelectorAll('canvas,svg')].filter(c=>c.clientWidth>200&&c.clientHeight>75).map(c=>{const {left,top,width,height}=c.getBoundingClientRect();return [left,top,width,height,c.labels||[]]})""")
                if not plots or not boxes:
                    p.screenshot(path=folder/(state+'.png'))
                    records[state]=[]
                    break
                idx=max(range(min(len(plots),len(boxes))),key=lambda i:len(plots[i].get('lines',[])))
                left,top,width,height,_=boxes[idx]
                p.screenshot(path=folder/(state+'.png'))
                candidates=[]
                for plot,(x,y,cw,ch,labels) in zip(plots,boxes):
                    for hit in overlaps(dict(plot,labels=labels)):
                        l,u,r1,b1=hit.pop('box')
                        hit['box']=[round(x+l*cw/plot['width']),round(y+u*ch/plot['height']),round(x+r1*cw/plot['width']),round(y+b1*ch/plot['height'])]
                        candidates.append(hit)
                records[state]=candidates
                for i,hit in enumerate(candidates[:4]):
                    l,u,r1,b1=hit['box']
                    x=max(0,l-105);y=max(0,u-92)
                    if x>=1440 or y>=900:continue
                    file=state+str(i)+'.png'
                    p.screenshot(path=folder/file,clip=dict(x=x,y=y,width=min(1440-x,r1-l+210),height=min(900-y,b1-u+184)))
                    hit['crop']=file
            save(root/'probes'/(tid+'.json'),records)
            p.close()
        b.close()


if __name__=='__main__':
    if '--dev' in sys.argv:
        from kline.agent.agent_harness import HOME
        from kline.agent.p0_agent import queries
        with ThreadPoolExecutor(3) as pool:list(pool.map(lambda q:batch(q,HOME),queries()))
    else:
        with ThreadPoolExecutor(5) as pool:list(pool.map(batch,held()))
