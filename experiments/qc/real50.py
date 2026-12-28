"""Frozen impact replay. Human feedback stored separately from blind jobs."""
import csv,json,random,hashlib,base64,gzip,sys,os,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from .impact import inspect
from .crossover import HOME,ROOT,read,save,setup
from .human_pairs import STORE
OUT=HOME/'real50'
def sha(b):return hashlib.sha256(b).hexdigest()
def draw(cohorts=(("fail",50),),seed=20261227,inventory_pool=False,queries=None):
    if (OUT/'pages.json').exists():return
    files=dict(map(json.loads,(STORE/'index.jsonl').open()))
    inv=list(csv.DictReader((ROOT.parent/'inventory.csv').open(encoding='utf-8-sig')))
    ids=set()
    seen=set()
    rawset=set()
    for root,dirs,fn in os.walk(ROOT/'evaluation'):
        if Path(root)==OUT:dirs[:]=[];continue
        ids.update(d for d in dirs if d.startswith('TR-'))
        for f in fn:
            p=Path(root)/f
            if f.endswith('.html') and p.stat().st_size<10000000:rawset.add(sha(p.read_bytes()))
            if f=='pages.json':
                for v in read(p).values():
                    if 'query' in v:seen.add(sha(v['query'].encode()))
            if f=='query.txt':seen.add(sha(p.read_text().strip().encode()))
    from .five_sample import IDS
    ids.update(IDS)
    seen.update(a['query_hash'] for a in inv if a['id'] in ids)
    rows=list(csv.DictReader((ROOT.parent/'K线单页候选.csv').open(encoding='utf-8-sig')))
    random.Random(seed).shuffle(rows)
    if inventory_pool:
        import re
        rows=[a for a in inv if a['query_K']=='1']
        random.Random(seed).shuffle(rows)
    pages={};gold={}
    for kind,n in cohorts:
        for a in rows:
            if a['result']!=kind or kind=='fail' and a['notes']!='1':continue
            i=a['id'];q=(queries or {}).get(i,a['preview']);h=a['query_hash']
            if i in ids or h in seen or sha(q.encode())!=h or len(files.get(i,[]))!=1:continue
            name,parts,_,deps,digest=files[i][0]
            if deps or digest in rawset:continue
            data=b''.join(gzip.decompress(base64.b64decode((STORE/(part+'.js')).read_bytes().split(b'"')[3])) for part in parts)
            assert sha(data)==digest
            if inventory_pool:
                symbols=re.findall(r'(?<![0-9])[0-9]{6}(?![0-9])|(?<=[(（])[A-Z]{2,5}(?=[)）])',q)
                if len(set(symbols))!=1 or symbols[0] not in data.decode('utf8','ignore'):continue
            k=sha(i.encode())[:10]
            path=OUT/'pages'/k/Path(name).name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
            pages[k]=dict(path=str(path),q=k,query=q)
            notes={key:v for key,v in json.loads(a['artifact']).items() if key.endswith('_note') and v}
            gold[k]=dict(notes=notes,kind=kind,id=i,sha=digest,hash=h)
            rawset.add(digest);seen.add(h)
            n-=1
            if not n:break
        assert n==0,n
    save(OUT/'gold.json',gold)
    save(OUT/'pages.json',dict(sorted(pages.items())))
    save(OUT/'inputs.json',{k:v['path'] for k,v in pages.items()})
def probe(item):
    k,a=item
    f=OUT/'impact'/k/'result.json'
    if f.exists():return
    r=inspect(a['path'],a['query'],f.parent)
    save(f,r)
    print(k,len(r['findings']),r.get('error','')[:30],flush=True)
if __name__=='__main__':
    draw()
    if sys.argv[1]=='probe':
        with ThreadPoolExecutor(5) as ex:list(ex.map(probe,read(OUT/'pages.json').items()))
