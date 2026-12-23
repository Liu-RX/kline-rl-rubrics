"""Deterministic replica-stratified pilot. No session or viewer inputs."""
import json,hashlib
from pathlib import Path
from .gateway import ROOT
from .generate import save

DATA=ROOT.parent/'pangu_stage2_kline_delivery_20261208'
OUT=ROOT/'evaluation/v2/pangu'


def build():
    sums={name.strip():h for h,name in (line.split('  ',1) for line in (DATA/'SHA256SUMS').read_text().splitlines())}
    def checked(p):
        if hashlib.sha256(p.read_bytes()).hexdigest()!=sums[p.relative_to(DATA).as_posix()]:
            raise ValueError(p)
    groups={}
    for run in json.loads((DATA/'index.json').read_text()):
        groups.setdefault(run['query_id'],[]).append(run)
    result=[]
    queries=[]
    for i,(key,runs) in enumerate(sorted(groups.items())):
        p=DATA/'queries'/(key+'.txt')
        checked(p)
        queries.append(dict(id=key,query=p.read_text(encoding='utf-8-sig').strip()))
        # Include primary and multi-page runs. Rotate replica priority across questions.
        runs.sort(key=lambda r:(not r['first_delivered'],-sum(s.endswith('.html') for s in r['delivered_files']),
                                  (r['replica']-i)%5))
        for r in runs[:3+int(i%3==0)]:
            home=DATA/'tasks'/r['run_id']/'workspace'
            for path in home.rglob('*'):
                if path.is_file() and path.name!='.DS_Store':
                    checked(path)
            files=json.loads((home/'delivery.json').read_text())['files']
            pages=[f for f in files if f.lower().endswith(('.html','.htm'))]
            if not pages or not all((home/f).is_file() for f in pages+['final_answer.md']):
                raise ValueError(home)
            result.append(dict(id=r['run_id'],query_id=key,pages=pages,primary=r['first_delivered']))
    save(OUT/'cases.json',result)
    save(OUT/'queries.json',queries)
    print(len(result),len(queries),sum(len(r['pages']) for r in result))


if __name__=='__main__':
    build()
