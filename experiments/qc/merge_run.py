from . import eight_run as run
from .crossover import HOME,read,save
from .delivery import load
import os,sys,hashlib,shutil,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=HOME/'v28_merge'
OUT=ROOT/'full'
def prepare():
    jobs=read(ROOT/'selection.json')
    pages={};split={};known=set();seen=set()
    for k,(i,h,q,g) in jobs.items():
        doc=ROOT/'archive'/k/'delivery.json'
        d=read(doc)
        if not h:
            if len(split.get(g,[]))>=6 or q in known:continue
            fs=[f for f in d['files'] if f.lower().endswith('.html')]
            if len(fs)!=1:continue
            h=d['files'][fs[0]]
            s=(doc.parent/'files'/fs[0]).read_text(errors='ignore')
            if not ('canvas' in s or 'svg' in s) or len(d['query'])>700 or 'K' not in d['query'].upper() or re.search('<script[^>]+src=',s,re.I):continue
            if h in seen:continue
        paths=[str(doc.parent/'files'/f) for f,v in d['files'].items() if v==h]
        assert paths and hashlib.sha256(Path(paths[0]).read_bytes()).hexdigest()==h
        assert hashlib.sha256(d['query'].encode()).hexdigest()==q
        known.add(q);seen.add(h)
        p=dict(q=k,path=paths[0],query=d['query'],delivery=str(doc))
        p['fingerprint']=load(p).digest
        pages[k]=p;split.setdefault(g,[]).append(k)
    save(ROOT/'deliveries.json',pages);save(ROOT/'split.json',split)
    jobs={k:p for k,p in pages.items() if k not in split['p0fresh100']}
    save(OUT/'pages.json',jobs);save(OUT/'inputs.json',{k:p['path'] for k,p in jobs.items()})
    print({g:len(ks) for g,ks in split.items()})
def main(mode):
    run.OUT=OUT
    if mode=='prepare':return prepare()
    if mode=='generate':
        with ThreadPoolExecutor(32) as pool:list(pool.map(run.generate,[(k,p['query']) for k,p in read(OUT/'pages.json').items()]))
    elif mode=='agent':run.agents()
    elif mode in ('visual','final'):run.stage(mode)
    elif mode in ('B','C','review'):
        from .supplemental import batch,review_all
        return review_all(OUT) if mode=='review' else batch(OUT,mode)
    else:raise ValueError(mode)
if __name__=='__main__':main(sys.argv[1])
