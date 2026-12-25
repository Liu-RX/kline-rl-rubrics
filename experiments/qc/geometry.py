"""Candidate locations, never deductions. All coordinates are viewport CSS pixels."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import re,json

DATE=re.compile(r'(?:\d{4}年|\d{1,2}月|(?:\d{4}[-/])?\d{1,2}[-/]\d{1,2})$')

def box(points):
    x,y=zip(*points)
    return min(x),min(y),max(x),max(y)

def intersect(a,b):
    x,y,r,d=max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])
    return (x,y,r,d) if r>x and d>y else None

def detect(ops,width=1440,height=900):
    labels=[]; bodies=[]; triangles=[]; lines=[]
    for i,(op,p,t) in enumerate(ops):
        if not p:continue
        b=box(p)
        if not intersect(b,(0,0,width,height)):continue
        if op=='text' and t.strip():labels.append((t,b))
        if op=='stroke' and len(p)>=12 and all(u[0]<v[0] for u,v in zip(p,p[1:])):
            lines.append((i,p))
        if op=='fill' and len(p)==3:triangles.append(b)
        if op=='rect' or (op=='fill' and 4<=len(p)<=8):
            if 1<=b[2]-b[0]<=38 and b[3]>b[1]:bodies.append((i,box(p[:4])))
    bases=Counter(b[3] for i,b in bodies)
    volume=[b for i,b in bodies if bases[b[3]]>=max(6,len(bodies)*.2)]
    candles=[(i,b) for i,b in bodies if bases[b[3]]<max(6,len(bodies)*.2)]
    def hit(kind,caption,b):
        return dict(kind=kind,label=caption,region=b)
    for (s,a),(t,b) in combinations(labels,2):
        if s!=t and DATE.fullmatch(s) and DATE.fullmatch(t) and (z:=intersect(a,b)):
            yield hit('date_overlap',s+' / '+t,z)
    for t,b in labels:
        if DATE.fullmatch(t):continue
        for m in triangles:
            if (z:=intersect(b,m)):yield hit('marker_text',t,z)
        for m in volume:
            if (z:=intersect(b,m)):yield hit('volume_text',t,z)
        if len(candles)>=6:
            for _,m in candles:
                if (z:=intersect(b,m)):yield hit('candle_text',t,z)
    if len(candles)<6:return
    for index,p in lines:
        for (x,y),(r,d) in zip(p,p[1:]):
            for i,(a,b,c,e) in candles:
                if i<=index or c<=x or a>=r:continue
                l,h=max(x,a),min(r,c)
                v,w=[y+(d-y)*(q-x)/(r-x) for q in (l,h)]
                if h-l>=3 and b<min(v,w) and max(v,w)<e:
                    yield hit('line_under_body','折线后绘制柱体',(l,round(min(v,w)),h,round(max(v,w))))

def candidates(folder):
    best={}
    for path in sorted(Path(folder).glob('*.json')):
        if not re.fullmatch(r'rest|wheel\d+|zoom(?:_\d+_\d+)?|panRest|drag',path.stem):continue
        for ops in json.loads(path.read_text()):
            for item in detect(ops):
                kind=item['kind']
                x,y,r,d=item['region']
                rank=((r-x)*max(1,d-y),path.stem.startswith(('wheel','zoom')))
                if kind not in best or rank>best[kind][0]:
                    best[kind]=(rank,dict(item,shot=path.stem))
    return [v for rank,v in best.values()]


def attach(source,folder,frames,rules,*,filtered=False):
    """Only hints and their exact source frames are given to the visual judge."""
    from shutil import copyfile
    additions={}
    for item in candidates(source):
        shot=item['shot']
        if shot not in additions:
            eid=max(e['id'] for e in frames)+1
            name=f'E{eid}.jpg'
            copyfile(source/(shot+'.jpg'),folder/name)
            additions[shot]=dict(id=eid,call=dict(tool='frame',shot=shot),
                                 result=dict(image=name,review_only=[]))
            frames.append(additions[shot])
        additions[shot]['result']['review_only'].append(item)
    rules['mark']+=' 也检查折线被后绘制的蜡烛遮断。只有影响辨认走势才扣。'
    for k in rules:
        rules[k]+=' region 是截图像素交集 [左,上,右,下]，可能因裁剪或透明而不可见。候选只是线索，必须看图验证。'
    return rules,frames
