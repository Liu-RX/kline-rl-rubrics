"""Check a completed Rollcraft judge output against the original case outside the actor."""
import argparse, hashlib, json
from pathlib import Path
from statistics import mean


def check(case,workspace,*,report=None):
    workspace=workspace.resolve(strict=True)
    def read(path):
        if path.is_symlink():raise ValueError('symlinked report')
        return json.loads(path.read_text())
    original=read(case/'hashes.json')
    for name,sha in original.items():
        p=workspace/'submission'/name
        if workspace not in p.resolve().parents or p.resolve()!=p.absolute() or hashlib.sha256(p.read_bytes()).hexdigest()!=sha:
            raise ValueError('modified input '+name)
    items=read(case/'criteria.json')['items']
    if report is None:report=read(workspace/'result.json')
    rows=report['rows']
    if len(rows)!=len(items) or sorted(r['id'] for r in rows)!=[i['id'] for i in items]:
        raise ValueError('rule coverage')
    for r in rows:
        i=items[r['id']-1]
        if type(r['score']) not in (float,int) or r['score'] not in ([0,.5,1] if i['visual'] else [0,1]):
            raise ValueError('score '+str(i['id']))
        if r['dimension'] not in list('FBKMV') or r['confidence'] not in ['高','低'] or not r['why'].strip():
            raise ValueError('missing evidence '+str(i['id']))
        if i['visual']:
            p=workspace/r['shot'].removeprefix('/app/')
            if workspace.resolve() not in p.resolve().parents or not p.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'):
                raise ValueError('screenshot '+str(i['id']))
    if not report['paths'] or not all(all(str(p.get(k,'')).strip() for k in ('entry','action','before','after')) for p in report['paths']):
        raise ValueError('interaction evidence')
    return dict(count=len(rows),score=mean(r['score'] for r in rows),paths=len(report['paths']),
                low=sum(r['confidence']=='低' for r in rows))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('case',type=Path)
    p.add_argument('workspace',type=Path)
    a=p.parse_args()
    print(check(a.case,a.workspace))
