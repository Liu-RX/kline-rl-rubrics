import hashlib,csv,random,json,re
from pathlib import Path
from .restore_archive import HOME,fetch
from collections import Counter
seen=set()
for f in Path('evaluation').rglob('pages.json'):
 data=json.load(open(f))
 for x in (data.values() if isinstance(data,dict) else data):
  if isinstance(x,dict) and 'query' in x:seen.add(hashlib.sha256(x['query'].encode()).hexdigest())
for f in Path('evaluation').rglob('query.txt'):seen.add(hashlib.sha256(f.read_text().strip().encode()).hexdigest())
rows=list(csv.DictReader(open('../inventory.csv',encoding='utf-8-sig')))
random.Random(20261230).shuffle(rows)
pool={}
for x in rows:
 if x['query_K']!='1' or x['result'] not in ('pass','fail') or x['query_hash'] in seen or x['html_count']!='1' or 'Sender (' in x['preview'] or x['result']=='fail' and x['notes']!='1':continue
 if not re.search(r"(?i)k *线|蜡烛图|日k|k图",x["preview"]):continue
 k=hashlib.sha256(x['id'].encode()).hexdigest()[:10]
 pool[k]=[x['id'],'',x['query_hash'],x['result']];seen.add(x['query_hash'])
print(Counter(v[-1] for v in pool.values()))
from . import restore_archive as ra
from .merge_run import read,save,load
from .next100_prepare import shape
import re
d=HOME/'trio200'
d.mkdir(exist_ok=True)
if not (d/'selection.json').exists():
 jobs={}
 for g,n in [('fail',346),('pass',100)]:
  jobs.update(dict([(k,x) for k,x in pool.items() if x[-1]==g][:n]))
 save(d/'selection.json',jobs)
if not (d/'extra/selection.json').exists():
 save(d/'extra/selection.json',{k:v for k,v in read(d/'selection.json').items() if v[-1]=='pass'})
if not (d/'archive.done').exists():
 ra.EXPORT=ra.EXPORT.replace("  assert answer and files","  if not answer or not files:continue")
 fetch(d)
 (d/'archive.done').touch()
if not (d/'extra/archive').exists():
 (d/'extra/archive').symlink_to(d/'archive',target_is_directory=True)
