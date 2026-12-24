"""On the Rollcraft host, verify and export compact results without raw wire data."""
import json, re, shutil
from collections import Counter
from pathlib import Path
from .check import check


def load(p):return json.loads(p.read_text())


def harvest(case,run,dest):
    target=dest/case.parent.name/case.name/run.name
    if (target/'audit.json').exists() and (target/'result.json').exists():return
    state=load(run/'state.json')
    if state['state'] not in ('completed','failed','error','cancelled','interrupted'):return
    ws=run/'workspace'
    target.mkdir(parents=True,exist_ok=True)
    recs=[load(p) for p in sorted((run/'wire').glob('*/receipt.json'))]
    cost=Counter()
    for r in recs:
        for k in ('prompt_tokens','completion_tokens','total_tokens'):
            cost[k]+=(r.get('usage') or {}).get(k) or 0
    result=dict(run=run.name,state=state['state'],seconds=round(state['updated']-state['started'],1),
                requests=len(recs),http_ok=sum(r.get('status')==200 for r in recs),**cost)
    if recs:
        msg=load(sorted((run/'wire').glob('*/outbound.json'))[-1])['messages']
        calls=[c['function'] for m in msg for c in m.get('tool_calls',[])]
        reads=set()
        for c in calls:
            if c['name']=='read':
                try:reads.add(json.loads(c['arguments'])['path'].removeprefix('/app/'))
                except (ValueError,KeyError,TypeError):pass
        args=' '.join(str(c['arguments']) for c in calls)
        result.update(tools=dict(Counter(c['name'] for c in calls)),read_images=sorted(x for x in reads if x.endswith('.png')),
          native='browser_inspect' in args,financial='recomputed.json' in args,
          browser_cli='agent-browser' in args,playwright='playwright' in args.lower())
    try:
        report=load(ws/'result.json')
        # The dimension is metadata, not a vote. Preserve every original grade.
        catalog=load(Path('five/expert')/(case.name.split('__')[0]+'.json')) if case.parents[1].name=='five' else None
        result['metadata_fixes']=[]
        for r in report['rows']:
            if catalog and r.get('dimension') not in list('FBKMV'):
                result['metadata_fixes'].append([r['id'],r.get('dimension')])
                r['dimension']=catalog['refs'][r['id']-1].lstrip('+')[0]
        verified=check(case,ws,report=report)
        if state['state']!='completed':raise ValueError('run incomplete')
        visual={i['id'] for i in load(case/'criteria.json')['items'] if i['visual']}
        missing=[]
        for r in report['rows']:
            if r['id'] not in visual:continue
            name=r['shot'].removeprefix('/app/')
            if name not in reads:missing.append(r['id'])
            path=ws/name
            if path.stat().st_size>12000000:continue
            shutil.copyfile(path,target/f"{r['id']}.png")
        result.update(verified,unread=missing)
        (target/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    except (ValueError,TypeError,KeyError,FileNotFoundError,AttributeError,IndexError) as exc:
        result['invalid']=str(exc)[:150]
    (target/'audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(case.parent.name,case.name,result.get('invalid','OK'),flush=True)


if __name__=='__main__':
    import sys
    root=Path(sys.argv[1] if len(sys.argv)>1 else 'five')
    for run in sorted(root.glob('[BCDESR]/k*/runs/*')):
        if (run/'state.json').is_file():harvest(run.parents[1],run,root/'verified')
