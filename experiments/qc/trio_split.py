"""Deterministic selection from archived deliveries. Exclude historical layouts."""
from .next100_prepare import HOME,shape,read,save,load,sha
import csv,json,re
from pathlib import Path
d=HOME/'trio200'
used=set()
for f in HOME.rglob('pages.json'):
    if d in f.parents:continue
    entries=read(f)
    for p in entries.values() if isinstance(entries,dict) else entries:
        path=Path(p.get('path') or '') if isinstance(p,dict) else Path()
        if path.is_file() and path.suffix.lower()=='.html':
            used.add(shape(path.read_text(errors='ignore')))
rows={x['id']:x for x in csv.DictReader(open('../inventory.csv',encoding='utf-8-sig'))}
jobs=read(d/'selection.json')
for arm in ('base','blind'):
    root=d/arm
    pages={};gold={}
    for g,n in [('fail',80),('pass',20)]:
        for k,(i,_,q,group) in jobs.items():
            if g!=group:continue
            doc=(d if g=='fail' else d/'extra')/'archive'/k/'delivery.json'
            if not doc.exists():continue
            a=read(doc)
            files=[x for x in a['files'] if x.lower().endswith('.html')]
            if len(files)!=1 or len(a['query'])>900:continue
            path=doc.parent/'files'/files[0]
            text=path.read_text(errors='ignore')
            if not re.search('canvas|svg',text,re.I) or re.search('<script[^>]+src=',text,re.I):continue
            sig=shape(text)
            if sig in used or q in used:continue
            assert sha(a['query'].encode())==q
            used.update([sig,q])
            p=dict(q=k,query=a['query'],path=str(path),delivery=str(doc))
            p['fingerprint']=load(p).digest
            pages[k]=p
            gold[k]=dict(id=i,kind=g,notes={t:v for t,v in json.loads(rows[i]['artifact']).items() if t.endswith('_note') and v})
            n-=1
            if not n:break
        print(arm,g,'missing',n)
    if len(pages)<100:break
    pages=dict(sorted(pages.items()))
    if (root/'pages.json').exists():
        assert read(root/'pages.json')==pages
        continue
    save(root/'gold.json',gold)
    for r in (root,root/'B'):
        save(r/'pages.json',pages)
        save(r/'inputs.json',{k:p['path'] for k,p in pages.items()})
    (root/'B/rules').symlink_to(root/'rules',target_is_directory=True)
