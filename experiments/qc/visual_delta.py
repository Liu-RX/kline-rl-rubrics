"""Independent ordinary visual checks. Never trigger a gate, confirmation or cap."""
from pathlib import Path
import hashlib,json,os,io
from copy import deepcopy
from PIL import Image
from kline.scoring.atomic import save,read
from kline.scoring.visual_pass import grade
from .root_review import review
from .range_evidence import range_frames
from kline.scoring.formal_reward import reprice

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def frame_pair(source,ref,folder,hint):
    with Image.open(source) as im:
        w,h=im.size
        l,t,r,b=hint['region']
        bounds=(max(0,int(l)-78),max(0,int(t)-45),min(w,int(r)+78),min(h,int(b)+45))
        if bounds[2]<=bounds[0] or bounds[3]<=bounds[1]:raise ValueError('outside frame')
        if 'original' in hint or 'metrics' in hint:
            bounds=(0,0,w,h)
        part=im.crop(bounds)
        part.thumbnail((w//2,140))
        part=part.resize((2*part.width,2*part.height))
        out=Image.new('RGB',(w,h+part.height+12),'#818181')
        out.paste(im);out.paste(part,(0,h+12))
        if 'original' in hint or 'metrics' in hint:out=im.copy()
        if hint.get('hover'):
            if Path(hint['hover']).name!=hint['hover']:raise ValueError('hover name')
            with Image.open(source.with_name(hint['hover']+'.jpg')) as hover:
                pair=Image.new('RGB',(w,out.height+h),'white')
                pair.paste(out);pair.paste(hover,(0,out.height))
                out=pair
        out.save(folder/f'E{ref}.jpg',quality=95)
        return bounds

def adjudicate(ask,query,source,folder,hints):
    if not hints:return dict(checks=[],groups=[])
    folder.mkdir(exist_ok=True,parents=True)
    frames=[];rules={};images={}
    for i,h in enumerate(hints,1):
        shot=h['shot']
        if Path(shot).name!=shot:raise ValueError('frame name')
        box=frame_pair(source/(shot+'.jpg'),i,folder,h)
        images[i]=folder/f'E{i}.jpg'
        frames.append(dict(id=i,call=dict(tool='frame',shot=shot,action=h.get('action'),crop=box),
            result=dict(image=images[i].name,review_only=[h])))
        rules[str(i)]=f"仅核验 E{i} 的 {h['kind']}，必须引用 E{i}。按操作描述核对各分图，未注明时上部原图下部为放大局部。明确指出受损对象、缺字或遮挡方向。文字仍可读时也要检查图标是否压字。日期只认容器实际裁切，报告切换的区间。几何数字非结论，空心风格、极小涨跌、图标锚点接触、正常留白、截图截边不扣。"
        if h.get('hover'):rules[str(i)]+="末图为同位置悬停。结合该日日期、开收盘和价格刻度核验实体缺口，缺乏对应读数时只记录疑点。"
    def checked(prompt,payload,imgs):
        ans=ask(prompt,payload,imgs)
        for i in images:
            if int(str(ans['rows'][str(i)][2]).lstrip('E'))!=i:raise ValueError('wrong state reference')
        return ans
    grade(checked,query,rules,frames,folder,[],1,folder/'first.json')
    rows=read(folder/'first.json')['rows']
    checks=[dict(ref=i,hint=h,value=row[0],why=row[1],action=frames[i-1]['call']) for i,(h,row) in enumerate(zip(hints,rows),1)]
    return dict(checks=checks,groups=[])

def apply(ask,query,d,report,folder,stage):
    d=deepcopy(d)
    names=list(d['rules'])
    existing=[dict(id=a['id'],reason=a['review']) for a in d['ledger'] if a['points']]
    checks=deepcopy(report['checks'])
    props=[dict(rule=names.index(c['hint']['owner'])+1,why=c['why'],ref=c['ref'],action=c['action'],object=c['hint']) for c in checks if c['value']<1]
    def verify(prompt,payload,pics):
        return ask(prompt+' 图片顺序见各候选kind。未注明时上方原图下方局部。按候选指定对象、状态、日期范围核对，核查被图标压住的字。existing已经计过的同根因应返回1并指出重复的行。若是不同操作状态下的独立损害须写明。保留的组只能沿用组内对应截图的规则。',dict(payload,existing=existing),pics)
    if props:
        review(verify,query,list(d['rules'].values()),props,{p['ref']:folder/("E%d.jpg"%p['ref']) for p in props},folder/'review.json')
        groups=read(folder/'review.json')['groups']
    else:groups=[]
    return charge(d,checks,groups,props,folder,stage)

def charge(d,checks,groups,props,folder,stage):
    # Sample count alone does not distinguish pan from selection. Only P0's
    # separate repeat8/repeat28 control can validate an interpolation defect.
    next_group=max((a.get('group',0) for a in d['ledger']),default=0)
    for g in groups:
        matches=[checks[props[i-1]['ref']-1] for i in g['ids']]
        for m in matches:m['review']=g
        g.pop('row',None)
        g.pop('root',None)
        if g['value']==1:continue
        if any(m['hint']['shot']=='drag28' for m in matches):
            g['rejected']='仅有1/28步差异，交由原专项8/28步复核，普通项不另扣'
            continue
        if not any(p['ref']==g['ref'] and p['rule']==g['rule'] for p in (props[i-1] for i in g['ids'])):
            g['rejected']='owner mismatch';continue
        key='R'+str(len(d['objective'])+g['rule'])
        a=next(t for t in d['ledger'] if t['id']==key)
        if a.get('actual') in ('S0','S1','S2'):
            a['why']=(a.get('why') or a['review'])+'；'+g['why']
            a['review']+='；'+g['why']
            a['value']=min(g['value'],a['value'])
        else:
            next_group+=1
            a.update(actual='S2',group=next_group,value=g['value'],review=g['why'],ref=[stage,g['ref']])
            a['why']=a['review']
        g.update(row=key,root=a['group'])
    d.setdefault('visualDelta',{})[stage]=dict(checks=checks,groups=groups,folder=str(folder))
    return reprice(d)

def ranges(src):
    events=[]
    range_frames(src,events)
    return [dict(h,action=e['call']) for e in events for h in e['result']['review_only']]
