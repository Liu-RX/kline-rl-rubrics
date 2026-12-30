"""Visual adjudication shared by archived and standalone evaluations."""
from pathlib import Path
import shutil,json
from kline.scoring.atomic import read,save
from kline.scoring.visual_pass import compile_visual,focus,VISUAL
from .geometry import attach,adjudicate,TARGET
from .extended import supplement,extra,KINDS

def score(ask,home,key,query,visual,objective,source,frames,history,*,complete_views=False):
    if not visual or not frames:
        raise ValueError('missing visual rules or screenshots')
    folder=home/'probes'/key
    base=folder.with_suffix('.json')
    dest=home/'supplement'/base.name
    rules=compile_visual(query,visual,any(e['result'].get('sliders') for e in history))
    if complete_views:
        for name in ('hover','range','volume'):
            rules.setdefault(name,VISUAL[name])
    rules,frames=focus(rules,frames,history)
    rules,frames=attach(source,folder,frames,rules,filtered=True)
    # An observed quantity panel is applicable even if not requested explicitly.
    hints=[(e['id'],h) for e in frames for h in e['result'].get('review_only',[])
           if isinstance(h,dict) and h.get('kind') in (TARGET|KINDS)]
    if any(h['kind']=='volume_text' for _,h in hints) and 'volume' not in rules:
        rules['volume']=VISUAL['volume']
    adjudicate(ask,query,rules,frames,folder,objective,len(visual),base)
    first=read(base)
    if [(x['row'][2],x['hint']) for x in first['checks']]!=[(i,json.loads(json.dumps(h))) for i,h in hints]:
        raise ValueError('unresolved primary candidates')
    supplement(ask,query,base.parent,key,source,dest)
    final=read(dest)
    added=final['checks'][len(hints):]
    if ([x['hint'] for x in added]!=json.loads(json.dumps(extra(source)))
        or final['checks'][:len(hints)]!=first['checks']
        or any(a[0]>b[0] for a,b in zip(final['rows'],first['rows']))):
        raise ValueError('supplement dropped evidence')
    return final

def frozen(ask,home,key,task,archive,source):
    # Read only the recorded frame selection, operations and browser observations.
    folder=home/'probes'/key
    folder.mkdir(parents=True,exist_ok=True)
    log=read(archive/key/'coverage.json')['log']
    byid={e['id']:e for e in log}
    frames=[]
    for shot in read(archive/(key+'.json'))['shots']:
        if shot['id'] not in byid:continue  # geometry will be rebuilt
        e=byid[shot['id']]
        name=e['result']['image']
        shutil.copyfile(archive/key/name,folder/name)
        frames.append(e)
    return score(ask,home,key,task['query'],task['agentSpec']['subjective'],
                 task['objective'],source,frames,log)

def live(ask,home,key,query,visual,objective,agent_folder,page,*,complete_views=False,evidence_plan=None,context_hash=""):
    """Retain autonomous evidence, add missing views and bind risks to exact frames."""
    from .capture import capture
    from .sample import D
    from .evidence import axis_review,clipped_dates
    from kline.scoring.visual_pass import coverage
    import hashlib
    page=Path(page).resolve()
    root=home/'browser'/key
    root.mkdir(parents=True,exist_ok=True)
    save(root/'inputs.json',{key:str(page)})
    for name in ('echarts.min.js','echarts-5.5.1.min.js'):
        if (D/name).is_file() and not (root/name).exists():
            (root/name).symlink_to(D/name)
    src=root/'geometry'/key
    stamp=src/'capture.json'
    fingerprint=hashlib.sha256(page.read_bytes()).hexdigest()
    if not stamp.exists() or read(stamp)!=fingerprint:
        if src.exists():shutil.rmtree(src)
        for opts in ({},{'sweep':True},{'sliders':True}):
            capture(key,base=root,geometry=True,narrow_width=760,**opts)
        if not (src/'sweep.json').exists():save(src/'sweep.json',{})
        save(stamp,fingerprint)
    from .merge_live import mode,prepare
    spec=None
    if evidence_plan is not None and mode():
        spec=prepare(root/'extension',page,query,evidence_plan,mode(),context_hash)
    states=read(src/'frames.json')
    sliders=read(src/'slider.json')['frames']
    observations=list(axis_review(states,True))[:1]
    clips=[(s,t) for s,v in {**states,**sliders}.items()
           if s in ('rest','initial','panRest','leftEdge','rightEdge') or s.startswith('wheel')
           for t in clipped_dates(v)]
    seen=set()
    for s,t in sorted(clips,key=lambda item:-item[1]['pixels']):
        location=(t['box'][0]<t['chart'][0],s.endswith('Edge') and t['box'][1]>t['chart'][3]-50)
        if location not in seen:
            observations.append(dict(id='E',shot=s,risk=True,evidence=t))
            seen.add(location)
    history=read(agent_folder/'decision.json')['log']
    refs=[e for e in history if 'image' in e['result'] and 'error' not in e['result']]
    rules=compile_visual(query,visual,bool(sliders) or any(e['result'].get('sliders') for e in refs))
    if complete_views:
        rules.update({name:VISUAL[name] for name in ('hover','range','volume')})
    folder=home/'probes'/key
    folder.mkdir(parents=True,exist_ok=True)
    frames=refs[:1]+refs[max(1,len(refs)-4):]
    def missing(items):return coverage(items,rules,bool(sliders),observations)[1]
    for e in refs:
        if e not in frames and len(missing(frames+[e]))<len(missing(frames)):frames.append(e)
    for e in frames:
        name=e['result']['image']
        shutil.copyfile(agent_folder/name,folder/name)
    mapping=dict(default='initial',hoverL='priceL',hoverR='priceR',zoom='wheel0',pan='panRest')
    history.append(dict(call=dict(tool='verify'),result=dict(observations=observations,sliders=sliders)))
    for tag in missing(frames):
        if tag not in missing(frames):continue
        shot=mapping.get(tag,tag.removeprefix('probe:'))
        if not (src/(shot+'.jpg')).is_file():continue
        ref=len(history)+1
        name=f'E{ref}.jpg'
        shutil.copyfile(src/(shot+'.jpg'),folder/name)
        call=dict(tool='frame',shot=shot)
        if tag=='narrow':call['width']=760
        e=dict(id=ref,call=call,result=dict(image=name))
        frames.append(e)
        history.append(e)
    save(folder/'coverage.json',dict(missing=missing(frames),log=history))
    if missing(frames):raise ValueError(f'{key}: missing {missing(frames)}')
    result=score(ask,home,key,query,visual,objective,src,frames,history,complete_views=complete_views)
    if spec:result['v28Spec']=spec
    return result
