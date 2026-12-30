"""Candidate locations, never deductions. All coordinates are viewport CSS pixels."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import re,json

from kline.scoring.kline_qc_evidence import DATE_LABEL as DATE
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
        if b[2]<=0 or b[3]<=0 or b[0]>=width or b[1]>=height:continue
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

def candidates(folder,filtered=False):
    best={}
    for path in sorted(Path(folder).glob('*.json')):
        if not re.fullmatch(r'rest|wheel\d+|zoom(?:_\d+_\d+)?|panRest|drag',path.stem):continue
        for ops in json.loads(path.read_text()):
            for item in detect(ops):
                kind=item['kind']
                x,y,r,d=item['region']
                if filtered:
                    if kind=='date_overlap':
                        a,b=item['label'].split(' / ')
                        if any(len(long)>len(short) and long[4:] in ('-'+short,'/'+short)
                               for long,short in [(a,b),(b,a)]):continue
                    if kind in ('volume_text','candle_text') and (d-y<2 or r-x<2):continue
                rank=((r-x)*max(1,d-y),path.stem.startswith(('wheel','zoom')))
                if kind not in best or rank>best[kind][0]:
                    best[kind]=(rank,dict(item,shot=path.stem))
    return [v for rank,v in best.values()]


def attach(source,folder,frames,rules,*,filtered=False,additional=()):
    """Only hints and their exact source frames are given to the visual judge."""
    from shutil import copyfile
    additions={}
    for item in candidates(source,filtered)+list(additional):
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


TARGET={'axis_collision':'axis','date_clip':'edge','date_overlap':'axis',
        'marker_text':'mark','candle_text':'mark','line_under_body':'mark','volume_text':'volume'}


def adjudicate(ask,query,rules,frames,folder,objective,weight,out):
    """Grade named probes separately, then cap their total effect within each visual item."""
    from kline.scoring.visual_pass import grade
    from kline.scoring.atomic import save,read
    from .extended import KINDS
    probes=[]
    for e in frames:
        for hint in e['result'].get('review_only',[]):
            if not isinstance(hint,dict):continue
            target=(TARGET | KINDS).get(hint.get('kind'))
            if target in rules:
                probes.append((target,e['id'],hint))
    expanded={k:v+' 下列独立核验的对象只在其对应核验项计分。本项只评其余缺陷。' for k,v in rules.items()}
    for i,(target,ref,hint) in enumerate(probes):
        expanded[f'probe{i}']=f'仅核验 E{ref} 的 {hint}，必须引用 E{ref}。只看该处是否真实遮挡，完整盖住常驻读数也算。正常光标、纯接触不扣。折线须影响走势辨认才扣。'
    def checked(prompt,payload,imgs):
        ans=ask(prompt,payload,imgs)
        for j,(_,ref,_) in enumerate(probes,len(rules)+1):
            if int(str(ans['rows'][str(j)][2]).lstrip('E'))!=ref:raise ValueError(f'R{j}须引用 E{ref}')
        return ans
    path=folder/'expanded.json'
    grade(checked,query,expanded,frames,folder,objective,weight,path)
    d=read(path)
    rows=d['rows'][:len(rules)]
    checks=[]
    for (k,ref,hint),row in zip(probes,d['rows'][len(rules):]):
        index=list(rules).index(k)
        checks.append(dict(target=k,hint=hint,row=row))
        if row[0]<1:
            prior=rows[index]
            why=row[1]+(f'；另见 E{prior[2]} '+prior[1] if prior[0]<1 else '')
            rows[index]=[min(prior[0],row[0]),why,ref]
    mean=sum(r[0] for r in rows)/len(rows)
    score=(sum(r[0] for r in objective)+weight*mean)/(len(objective)+weight)
    save(out,dict(d,rules=rules,rows=rows,visual=mean,score=score,checks=checks))
