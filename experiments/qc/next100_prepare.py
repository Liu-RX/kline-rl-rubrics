"""Select before scoring. No label text in the paired judge manifests."""
import csv, hashlib, re, os
from collections import Counter
from pathlib import Path
from .merge_run import HOME,read,save,load

D=HOME/'next100'
def sha(data):
    return hashlib.sha256(data).hexdigest()

def shape(text):
    # Conservative exact template signature, ignoring literal names and data.
    tokens=re.findall(r'<\s*([a-zA-Z][\w-]*)\b|\b([A-Za-z_$][\w$]*)\s*\(',text)
    return sha(' '.join((a or b) for a,b in tokens).encode()) if len(tokens)>40 else sha(text.encode())

def prepare():
    assert (D/'archive.done').exists() or os.environ.get('QC_VERIFY_INDIVIDUAL')=='1'
    jobs={**read(D/'selection.json'),**read(D/'reserve.json')}
    inventory={x['id']:x for x in csv.DictReader(open('../inventory.csv',encoding='utf-8-sig'))}
    used_hash=set()
    used_layout=set()
    used_query=set()
    for file in HOME.rglob('pages.json'):
        if D in file.parents:continue
        data=read(file)
        for p in data.values() if isinstance(data,dict) else data:
            if not isinstance(p,dict):continue
            if p.get('query'):used_query.add(sha(p['query'].strip().encode()))
            if not p.get('path'):continue
            path=Path(p['path'])
            if path.suffix.lower()!='.html' or not path.is_file():continue
            payload=path.read_bytes()
            if sha(payload) not in used_hash:used_layout.add(shape(payload.decode(errors='ignore')))
            used_hash.add(sha(payload))
    pages={};gold={};audit={};skip=Counter()
    counts={'fail':80,'pass':20}
    for k,(i,_,q,g) in jobs.items():
        if not counts[g]:continue
        root=D/'raw'/k
        if not (root/'answer.json').is_file() or not (root/'artifacts/manifest.json').exists():
            skip['missing']+=1;continue
        answer=read(root/'answer.json')
        query=(root/'query.txt').read_text().strip()
        assert sha(query.encode())==q and inventory[i]['result']==g
        if not answer or q in used_query or len(query)>900:
            skip['query or answer']+=1;continue
        records=read(root/'artifacts/manifest.json')
        files={}
        scope='workspace' if (root/'artifacts/workspace').is_dir() else 'html'
        for r in records:
            rel=Path(r['exported_path']).relative_to(Path('samples')/i/'artifacts')
            assert '..' not in rel.parts
            if rel.parts[0]!=scope:continue
            f=root/'artifacts'/rel
            assert f.is_file() and sha(f.read_bytes())==r['sha256']
            files[str(rel)]=r['sha256']
        html=[f for f in files if f.lower().endswith('.html')]
        if len(html)!=1:
            skip['html count']+=1;continue
        path=html[0]
        text=(root/'artifacts'/path).read_text(errors='ignore')
        if not re.search('canvas|svg',text,re.I) or re.search('<script[^>]+src=',text,re.I):
            skip['renderer']+=1;continue
        sig=shape(text)
        if files[path] in used_hash or sig in used_layout:
            skip['duplicate']+=1;continue
        dest=D/'archive'/k
        for rel in files:
            f=dest/'files'/rel
            f.parent.mkdir(parents=True,exist_ok=True)
            if not f.exists():os.link(root/'artifacts'/rel,f)
        doc=dest/'delivery.json'
        save(doc,dict(query=query,answer=answer,files=files))
        p=dict(q=k,query=query,path=str(dest/'files'/path),delivery=str(doc))
        p['fingerprint']=load(p).digest
        used_query.add(q);used_hash.add(files[path]);used_layout.add(sig)
        pages[k]=p
        gold[k]=dict(id=i,kind=g,notes={t:v for t,v in __import__('json').loads(inventory[i]['artifact']).items() if t.endswith('_note') and v})
        audit[k]=dict(template=sig,sha=files[path],scope=scope,query=q)
        counts[g]-=1
    print(counts,skip,Counter(x['scope'] for x in audit.values()),'reserve',len(set(pages)-read(D/'selection.json').keys()))
    assert not any(counts.values())
    pages=dict(sorted(pages.items()))
    if (D/'pages.json').exists():assert read(D/'pages.json')==pages
    save(D/'gold.json',gold);save(D/'audit_inputs.json',audit)
    for root in [D,D/'A',D/'B']:
        save(root/'pages.json',pages)
        save(root/'inputs.json',{k:v['path'] for k,v in pages.items()})
        if root!=D and not (root/'rules').is_symlink():(root/'rules').symlink_to(D/'rules',target_is_directory=True)
if __name__=='__main__':prepare()
