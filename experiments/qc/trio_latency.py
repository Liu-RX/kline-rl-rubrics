"""Replay the two model queues with recorded call times only. No wall-time claims."""
from .trio_truth import D,read
from statistics import median
from collections import defaultdict
from heapq import heapreplace

def schedule(costs):
    free=[0]*44
    for seconds in costs:heapreplace(free,free[0]+seconds)
    return max(free)
for arm in ('base','blind'):
    root=D/arm/'B'
    groups=defaultdict(list)
    for f in root.glob('**/calls/*.json'):
        r=read(f)
        if 'seconds' in r:groups[f.relative_to(root).parts[0]].append(r['seconds'])
    print(arm,sum(map(len,groups.values())),sum(map(sum,groups.values()))/3600)
    for stage,values in groups.items():
        print(stage,len(values),round(median(values)),round(sorted(values)[int(.95*len(values))]))
    costs=[]
    for branch in 'BC':
        folders=root/'supplemental'/branch/'runs'
        costs.append(schedule([sum(read(f)['seconds'] for f in (folders/k/'calls').glob('*.json')) for k in read(root/'pages.json')]))
    print('sequential vs concurrent, minutes',round(sum(costs)/60,2),round(max(costs)/60,2))
