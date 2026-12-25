"""Join final deductions to independent issue annotations, never loaded by judges."""
from .full_specs import OUT, D, PREV, read, save, samples
from .issue_report import rows
import json,hashlib,sys
from collections import Counter
from pathlib import Path

arms=('flash','neon')
def cases():
    notes=read(OUT/'notes.json') if (OUT/'notes.json').exists() else {}
    for k,base,p in samples():
        spec=OUT/'rules'/f'{k}.json'
        spec_data=read(spec) if spec.exists() else {}
        label=read((D if base==D else PREV)/'labels.json')[int(k[1:])]
        items=[s[1:] for s,_ in rows.get(k,[])]
        data=dict(key=k,review=notes.get(k,{}),objective=len(spec_data.get('agentSpec',{}).get('objective',[])),query=spec_data.get('query',''),human=items,notes=json.loads(label['artifact']),
                  page='../'+str(p.relative_to(D)),judges={},terms=[])
        for a in arms:
            file=OUT/a/'results'/f'{k}.json'
            if not file.exists():continue
            result=read(file)
            assert hashlib.sha256(spec.read_bytes()).hexdigest()==result['spec']
            assert not data['terms'] or data['terms']==result['terms']
            data['terms']=result['terms']
            folder=OUT/a/'runs'/k
            first=read(folder/'decision.json')
            second=read(folder/'self.json')
            log=first['log']
            acts=[x['call']['tool'] for x in log if 'error' not in x['result']]
            items_out=[]
            for i,(v,why,e,phase) in enumerate(result['rows'],1):
                event=(first if phase=='decision' else second)['log'][e-1]
                assert event['id']==e and 'error' not in event['result']
                image=event['result'].get('image') if isinstance(event['result'],dict) else None
                if image:
                    path=folder/image
                    if phase=='self' and event['call']['tool']!='view':path=folder/'self'/image
                    assert path.is_file(),path
                    image=str(path.relative_to(OUT))
                items_out.append(dict(i=i,v=v,why=why,ref=e,phase=phase,img=image,tool=event['call']['tool']))
            data['judges'][a]=dict(score=result['score'],rows=items_out,actions=acts,rounds=len(first['plans']))
        yield data

def listing():
    for c in cases():
        if not c['judges']:continue
        print(c['key'], ' '.join(str(i)+v for i,v in enumerate(c['human'],1)))
        for a,d in c['judges'].items():
            print(a[0], ' '.join(f"{r['i']}:{r['why']}" for r in d['rows'] if r['v']<1) or 'PASS')

def join(data):
    # Token syntax R=1,2 for same issue(s), R=x for unlabelled scope,
    # R=u for a comparable but unmatched deduction. Never infer a hit from dimension.
    annotations={}
    for f in sorted((OUT/'audit').glob('*.txt')):
        for line in f.read_text().splitlines():
            if not line.strip() or line.startswith('#'):continue
            k,a,*links=line.split()
            assert (k,a) not in annotations
            annotations[k,a]={int(r):v for r,v in (s.split('=') for s in links)}
    for c in data:
        for a,d in c['judges'].items():
            ref=annotations.get((c['key'],a[0]))
            expected={t['i'] for t in d['rows'] if t['v']<1}
            if not expected:ref={}
            if ref is None:continue
            assert set(ref)==expected,(c['key'],a,expected,ref)
            hit=set()
            for t in d['rows']:
                if t['v']==1:continue
                match=ref[t['i']]
                t['match']=match
                if match not in ('u','x'):
                    indices=set(map(int,match.split(',')))
                    assert min(indices)>=1 and max(indices)<=len(c['human'])
                    hit.update(indices)
            d['hit']=sorted(hit)

def stats(data,a):
    s=Counter()
    for c in data:
        d=c['judges'].get(a)
        if not d or 'hit' not in d:continue
        s['pages']+=1
        s['score']+=d['score']
        s['hits']+=len(d['hit'])
        s['issues']+=len(c['human'])
        if not c['human']:
            s['controls']+=1
            s['flagged']+=any(t.get('match')=='u' for t in d['rows'])
            s['allFlagged']+=d['score']<1
        for t in d['rows']:
            if t['v']==1:continue
            s['cuts']+=1
            s[{'x':'other','u':'unmatched'}.get(t['match'],'matched')]+=1
    return s

if __name__=='__main__':
    if 'list' in sys.argv:listing()
    else:
        data=list(cases())
        join(data)
        for a in arms:print(a,stats(data,a))
        page=Path(__file__).with_name('full_board.html').read_text()
        (OUT/'index.html').write_text(page.replace('__BATCH__',json.dumps(data,ensure_ascii=False).replace('<','\\u003c')))
