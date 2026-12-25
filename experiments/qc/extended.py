"""Additional geometry probes for archived Canvas traces. No labels or query identifiers."""
import json
import re
from .geometry import box,intersect,DATE

KINDS={'label_background':'mark','wick_text':'mark','canvas_edge':'edge','marker_edge':'edge'}

def overlaps(ops,canvas):
    texts=[]; wicks=[]; bodies=[]; markers=[]; backgrounds=[]
    for idx,(op,pts,t) in enumerate(ops):
        if not pts:continue
        a,b,c,d=rect=box(pts)
        if op=='text' and t.strip():texts.append((idx,t,rect))
        if op=='stroke' and len(pts)==2 and c-a<=1 and 3<=d-b<120:
            wicks.append((idx,a,b,d))
        if op=='fill' and len(pts)==3:markers.append(rect)
        if op=='rect' or op=='fill' and 4<=len(pts)<=8:
            if 1<=c-a<=34 and d>b:
                bodies.append((idx,box(pts[:4])))
                if len(pts)>=6:
                    wicks.append((idx,(a+c)//2,b,d))
            if 22<=c-a<=240 and 10<=d-b<=60:backgrounds.append((idx,rect))
    def boundary(kind,label,rect):
        a,b,c,d=rect
        if not intersect(rect,canvas):return
        cut=max(canvas[0]-a,canvas[1]-b,c-canvas[2],d-canvas[3])
        if cut>=2:yield dict(kind=kind,label=label,region=rect,cut=cut)
    for m in markers:
        yield from boundary('marker_edge','标记',m)
    for i,t,rect in texts:
        yield from boundary('canvas_edge',t,rect)
        if DATE.fullmatch(t):continue
        for j,x,y,end in wicks:
            if not (rect[0]+1<x<rect[2]-1 and min(end,rect[3])-max(y,rect[1])>=3):continue
            for n,(l,u,r,v) in bodies:
                if abs(n-j)>2 or not l-1<=x<=r+1 or v<y or u>end:continue
                for top,bot in ((y,u),(v,end)):
                    a,b=max(top,rect[1]),min(bot,rect[3])
                    if b-a>=3:yield dict(kind='wick_text',label=t,region=[x-1,a,x+1,b])
        for j,bg in backgrounds:
            if not 0<i-j<=4 or intersect(rect,bg)!=rect:continue
            for n,body in bodies:
                if n>=j:continue
                z=intersect(bg,body)
                if z and z[2]-z[0]>=2 and z[3]-z[1]>=3:
                    yield dict(kind='label_background',label=t,region=z)

def extra(folder):
    states={}
    for name in ('frames','sweep'):
        states.update(json.loads((folder/(name+'.json')).read_text()))
    best={}
    for shot,charts in sorted(states.items()):
        if not re.fullmatch(r'rest|wheel\d+|zoom_\d+_\d+|panRest',shot):continue
        layers=json.loads((folder/(shot+'.json')).read_text())
        if len(charts)!=len(layers):continue
        for chart,ops in zip(charts,layers):
            for h in overlaps(ops,chart['box']):
                a,b,c,d=h['region']
                if not intersect(h['region'],(0,0,1440,900)):continue
                key=h['kind']
                rank=h.get('cut',(c-a)*(d-b))
                if key not in best or rank>best[key][0]:best[key]=(rank,dict(h,shot=shot))
    return [item for rank,item in best.values()]
