"""Localise suspicious drawings, never assign points based on geometry."""
from collections import Counter
from .geometry import box,intersect,detect
from .range_evidence import browser,sync_playwright,limited,save

def locate(ops,chart):
    x,y,r,d=chart
    bodies=[];wicks=[];pairs=[];dots=[]
    for i,(kind,pts,line) in enumerate(ops):
        if not pts:continue
        a,b,c,e=box(pts)
        if kind=='circle' and 5<=c-a<=36 and b<y-1<e and e>y:dots.append((a,b,c,e))
        if kind=='stroke' and len(pts) in (2,4) and a==c and e>b:wicks.append((i,pts))
        if kind not in ('rect','outline') or not 1<=c-a<=38:continue
        bodies.append((a,b,c,e))
        if kind!='outline':continue
        near=[p for j,p in wicks[-3:] if i-j<=4 and len(p)==4 and abs(p[0][0]-(a+c)/2)<=.6]
        if len(near)==1:
            p=near[0]
            gap=abs(p[1][1]-p[2][1])
            if min(abs(b-p[j][1]) for j in [1,2])<=2:pairs.append((gap,e-b,(a,min(b,p[1][1],p[2][1]),c,max(e,p[1][1],p[2][1])),line))
    bad=[v for v in pairs if v[0]>=4 and v[1]<=1]
    if len({z[2][0] for z in bad})>=4 and len(bad)>.2*len(pairs):
        gap,h,region,line=max(bad,key=lambda v:v[0])
        yield dict(owner='R',kind='多根实体塌缩与分段影线缺口，排除正常空心和微小价差',region=region,
                   samples=len(pairs),suspect=len(bad),gap=gap,height=h,line=line)
    if dots:
        yield dict(owner='E',kind='圆形标记上缘是否被容器截断',region=dots[0],circles=sorted(set(dots)),chart=chart)
    bases=Counter(v[3] for v in bodies)
    vols=[v for v in bodies if bases[v[3]]>=max(6,len(bodies)*.2) and v[3]>y+.6*(d-y)]
    if vols:
        lower=max(v[3] for v in vols)
        candles=[v for v in bodies if v[3]<lower-4 and v not in vols]
        candles.extend((a-1,b,c+1,e) for _,pts in wicks for a,b,c,e in [box(pts)] if e<lower-4)
        hits=[(v,z,t) for v in vols for t in candles if abs(sum(v[::2])-sum(t[::2]))<=2 and t[1]<v[1]
              and (z:=intersect(v,t)) and z[3]-z[1]>=2]
        if hits:
            v,z,t=max(hits)
            yield dict(owner='C',kind='蜡烛或下影线是否压入量柱，排除正常叠放',region=z,volume=v,price=t,
                       adjacent=sorted(vols,key=lambda u:abs(u[0]-v[0]))[1:3])
    seen=set()
    for h in detect(ops):
        if h['kind']=='marker_text' and h['label'] not in seen:
            seen.add(h['label'])
            yield dict(h,kind='三角标记是否压字，另查文字是否挡蜡烛',owner='C')

RECTS="""()=>[...document.querySelectorAll('canvas')].filter(el=>el.checkVisibility()).map(el=>{
 const {left,top,right,bottom}=el.getBoundingClientRect();return [left,top,right,bottom]
}).filter(([x,y,r,b])=>r-x>=200&&b-y>=80)"""
@limited
def capture(path,folder):
    folder.mkdir(exist_ok=True,parents=True)
    hints=[];states=[]
    with sync_playwright() as pw:
        b,p=browser(pw,path,True)
        rects=p.evaluate(RECTS)
        if rects:
            x,y,r,d=max(rects,key=lambda t:(t[2]-t[0])*(t[3]-t[1]))
            p.evaluate('v=>scrollBy(0,v)',(y+d)/2-450)
            p.wait_for_timeout(300)
        for shot in ['initial','zoom']:
            rects=p.evaluate(RECTS)
            if not rects:break
            if shot=='zoom':
                x,y,r,d=max(rects,key=lambda t:(t[2]-t[0])*(t[3]-t[1]))
                p.mouse.move((x+r)/2,(y+d)/2)
                p.mouse.wheel(0,-360);p.wait_for_timeout(430);p.mouse.move(1,1);p.wait_for_timeout(240)
                rects=p.evaluate(RECTS)
            ops=p.evaluate('window.__qcGeometry()')
            p.screenshot(path=folder/(shot+'.jpg'),quality=96)
            states.append(dict(shot=shot,charts=rects,ops=list(map(len,ops))))
            for j,(trace,chart) in enumerate(zip(ops,rects)):
                for h in locate(trace,chart):
                    l,t,u,v=h['region']
                    if not (0<(l+u)/2<1440 and 0<(t+v)/2<900):continue
                    if any(a['card']==j and a['kind']==h['kind'] and a.get('label')==h.get('label') for a in hints):continue
                    hints.append(dict(h,shot=shot,card=j,action='滚轮 -360' if shot=='zoom' else '默认画面'))
            for hint in hints:
                if hint['shot']!=shot or hint['owner']!='R':continue
                a,t,c,e=hint['region']
                p.mouse.move((a+c)/2,(t+e)/2)
                p.wait_for_timeout(350)
                hint['hover']=shot+'_hover'+str(hint['card'])
                p.screenshot(path=folder/(hint['hover']+'.jpg'),quality=96)
                p.mouse.move(1,1)
        b.close()
    result=dict(states=states,hints=hints[:8],status='observed' if states else 'no_canvas')
    save(folder/'observations.json',result)
    return result
