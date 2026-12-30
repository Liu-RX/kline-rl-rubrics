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


def supplement(ask,query,base,key,source,out):
    """Freeze accepted decisions. Review only new probes, without exposing any old scores."""
    from kline.scoring.atomic import read,save
    from shutil import copytree,copyfile
    from kline.scoring.visual_pass import grade
    d=read(base/out.name)
    folder=out.parent/key
    copytree(base/key,folder,dirs_exist_ok=True)
    frames=[]
    rules={}
    hints=extra(source)
    for h in hints:
        ref=max(s['id'] for s in d['shots'])+1
        shot=h['shot']
        name=f'E{ref}.jpg'
        copyfile(source/(shot+'.jpg'),folder/name)
        action=dict(tool='frame',shot=shot)
        frames.append(dict(id=ref,call=action,result=dict(image=name,review_only=[h])))
        d['shots'].append(dict(id=ref,action=action,hints=[h]))
        rules[str(ref)]=f'仅判断 E{ref} 的 {h}。必须引用 E{ref}。region 是像素包围框，不代表确有遮挡。找出具体对象、位置和受损读数，贴近或正常出屏不扣。'
    if frames:
        def checked(prompt,payload,imgs):
            ans=ask(prompt,payload,imgs)
            for j,ref in enumerate(rules,1):
                if int(str(ans['rows'][str(j)][2]).lstrip('E'))!=int(ref):raise ValueError(f'R{j}须引用 E{ref}')
            return ans
        result=folder/'additional.json'
        grade(checked,query,rules,frames,folder,[],1,result)
        for hint,row in zip(hints,read(result)['rows']):
            target=KINDS[hint['kind']]
            d['checks'].append(dict(target=target,hint=hint,row=row,supplement=True))
            idx=list(d['rules']).index(target)
            old=d['rows'][idx]
            if row[0]<1:
                why=row[1]+(f'；另见 E{old[2]} '+old[1] if old[0]<1 else '')
                d['rows'][idx]=[min(row[0],old[0]),why,row[2]]
    d['visual']=sum(r[0] for r in d['rows'])/len(d['rows'])
    w=d['visualWeight']
    d['score']=(sum(r[0] for r in d['objective'])+w*d['visual'])/(len(d['objective'])+w)
    save(out,d)
