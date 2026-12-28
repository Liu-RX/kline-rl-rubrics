from experiments.qc.restore_archive import *
from collections import Counter
seen=set()
for f in Path('evaluation').rglob('pages.json'):
 data=json.load(open(f))
 for x in (data.values() if isinstance(data,dict) else data):
  if isinstance(x,dict) and 'query' in x:seen.add(hashlib.sha256(x['query'].encode()).hexdigest())
for f in Path('evaluation').rglob('query.txt'):seen.add(hashlib.sha256(f.read_text().strip().encode()).hexdigest())
rows=list(csv.DictReader(open('../inventory.csv',encoding='utf-8-sig')))
random.Random(20270109).shuffle(rows)
pool={}
for x in rows:
 if x['query_K']!='1' or x['result'] not in ('pass','fail') or x['query_hash'] in seen or x['html_count']!='1' or 'Sender (' in x['preview'] or x['result']=='fail' and x['notes']!='1':continue
 if not __import__("re").search(r"(?i)k *线|蜡烛图|日k|k图",x["preview"]):continue
 k=hashlib.sha256(x['id'].encode()).hexdigest()[:10]
 pool[k]=[x['id'],'',x['query_hash'],x['result']];seen.add(x['query_hash'])
print(Counter(v[-1] for v in pool.values()))
from .merge_run import read,save,load
import re
d=HOME/'quality100'
counts={'fail':80,'pass':20}
if not (d/'selection.json').exists():
 jobs={}
 for g,n in counts.items():
  jobs.update(dict([(k,x) for k,x in pool.items() if x[-1]==g][:2*n]))
 save(d/'selection.json',jobs)
jobs=read(d/'selection.json')
if not (d/'archive.done').exists():
 from . import restore_archive as ra
 ra.EXPORT=ra.EXPORT.replace("  assert answer and files","  if not answer or not files:continue")
 fetch(d)
 (d/'archive.done').touch()
digests={x['sha'] for f in HOME.glob('*/gold.json') for x in (read(f).values() if isinstance(read(f),dict) else []) if isinstance(x,dict) and 'sha' in x}
digests.update(x[1] for x in read(ROOT/'selection.json').values())
pages={};gold={};byid={x['id']:x for x in rows}
for k,(i,_,q,g) in jobs.items():
 if not counts[g]:continue
 doc=d/'archive'/k/'delivery.json'
 if not doc.exists():continue
 a=read(doc);fs=[f for f in a['files'] if f.lower().endswith('.html')]
 if len(fs)!=1:continue
 f=doc.parent/'files'/fs[0];h=a['files'][fs[0]]
 if h in digests or len(a['query'])>900:continue
 s=f.read_text(errors='ignore')
 if not re.search('canvas|svg',s,re.I) or re.search('<script[^>]+src=',s,re.I):continue
 p=dict(q=k,path=str(f),query=a['query'],delivery=str(doc))
 p['fingerprint']=load(p).digest
 pages[k]=p;digests.add(h);counts[g]-=1
 gold[k]=dict(id=i,kind=g,notes={t:v for t,v in json.loads(byid[i]['artifact']).items() if t.endswith('_note') and v})
print(counts)
assert not any(counts.values())
save(d/'gold.json',gold)
save(d/'pages.json',dict(sorted(pages.items())))
save(d/'inputs.json',{k:v['path'] for k,v in pages.items()})
