"""Reconstruct the fixed random draw, without passing feedback to the evaluator.

Seed 20261226, first five of 143 eligible failures in CSV order after shuffle.
Excluded query hashes under evaluation/**/samples/TR-* at draw time. Required
a note, a standalone archived HTML, and a full SHA-verified query. IDs are
pinned here so more runs in evaluation/ cannot change the sample.
"""
import base64,csv,gzip,hashlib,json
from pathlib import Path
from .crossover import HOME,ROOT,save
from .human_pairs import STORE
IDS=('TR-finpass261026-25f84f5d4a3c79f59d4e','TR-kl261112-v2finv3_005224_q1',
     'TR-finpass261026-e3e11b9ac30bca00db44','TR-finpass261026-60b39ba96baa031ff0f6',
     'TR-finpass261026-a3c89a24bb566c98f3b8')

def records():
    with (ROOT.parent/'K线单页候选.csv').open(encoding='utf-8-sig') as f:
        index={r['id']:r for r in csv.DictReader(f) if r['id'] in IDS}
    for item in IDS:
        yield hashlib.sha256(item.encode()).hexdigest()[:10],index[item]

def prepare():
    root=HOME/'five'
    files=dict(json.loads(line) for line in (STORE/'index.jsonl').read_text().splitlines())
    pages={}
    for k,r in records():
        assert r['result']=='fail' and r['notes']=='1'
        assert hashlib.sha256(r['preview'].encode()).hexdigest()==r['query_hash']
        (entry,)=files[r['id']]
        name,parts,_,deps,sha=entry
        assert not deps
        raw=b''.join(gzip.decompress(base64.b64decode((STORE/(h+'.js')).read_bytes().split(b'"')[3])) for h in parts)
        assert hashlib.sha256(raw).hexdigest()==sha
        dest=root/'pages'/k/Path(name).name
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(raw)
        pages[k]=dict(q=k,path=str(dest),query=r['preview'])
    assert len(set(p['query'] for p in pages.values()))==5
    save(root/'pages.json',pages)
    save(root/'inputs.json',{k:v['path'] for k,v in pages.items()})

if __name__=='__main__':prepare()
