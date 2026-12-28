"""Freeze selection once. Export only the delivery manifest and final answer via SSH."""
import csv,hashlib,json,random,shlex,subprocess,tarfile
from pathlib import Path
from .merge_run import ROOT,HOME,prepare
EXPORT=r"""import sys,json,hashlib,tarfile,io
from pathlib import Path
def sha(data):return hashlib.sha256(data).hexdigest()
def put(name,data):
 t=tarfile.TarInfo(name);t.size=len(data);t.mode=0o600
 out.addfile(t,io.BytesIO(data))
with tarfile.open(fileobj=sys.stdout.buffer,mode='w|gz') as out:
 for k,(i,html,digest,_) in json.load(sys.stdin).items():
  p=Path('samples')/i
  assert Path(i).name==i and i not in ('.','..') and k.isalnum()
  query=(p/'query.txt').read_text().strip()
  assert sha(query.encode())==digest
  answer=''
  for l in (p/'trajectory.jsonl').open():
   if 'final_answer' in l:
    a=json.loads(l)
    if a['type']=='final_answer':answer=a['payload'].get('content') or answer
  files={}
  records=json.load((p/'artifacts/manifest.json').open())
  roots={Path(r['exported_path']).relative_to(p/'artifacts').parts[0] for r in records}
  scope='workspace' if 'workspace' in roots else 'html' if 'html' in roots else None
  for row in records:
   f=Path(row['exported_path'])
   rel=f.relative_to(p/'artifacts')
   assert '..' not in rel.parts and not f.is_symlink()
   assert f.resolve().is_relative_to((p/'artifacts').resolve())
   if scope and rel.parts[0]!=scope:continue
   if rel.parts[0] in {'projects','workdir','trajectory.json','screening.json'}:continue
   data=f.read_bytes()
   assert sha(data)==row['sha256']
   files[str(rel)]=row['sha256']
   put(k+'/files/'+str(rel),data)
  assert answer and files
  put(k+'/delivery.json',json.dumps(dict(query=query,answer=answer,files=files),ensure_ascii=False).encode())
"""

def select(d):
    jobs={}
    seen=set()
    for f in Path('evaluation').rglob('pages.json'):
     for x in json.load(open(f)).values():
      if 'query' in x:seen.add(hashlib.sha256(x['query'].encode()).hexdigest())
    for group in ('sealed50','p0fresh100'):
     for k,x in json.load(open(d/group/'gold.json')).items():jobs[k]=[x['id'],x['sha'],x['hash'],group]
    rows=list(csv.DictReader(open('../inventory.csv',encoding='utf-8-sig')))
    random.Random(20270108).shuffle(rows)
    for g in ('pass','fail'):
     n=0
     for x in rows:
      if x['query_K']!='1' or x['result']!=g or x['query_hash'] in seen or x['html_count']!='1' or 'Sender (' in x['preview'] or g=='fail' and x['notes']!='1':continue
      k=hashlib.sha256(x['id'].encode()).hexdigest()[:10]
      jobs[k]=[x['id'],'',x['query_hash'],g];seen.add(x['query_hash']);n+=1
      if n==23:break
    with (d/'v28_merge/selection.json').open('x') as out:json.dump(jobs,out)

def fetch(d):
    with subprocess.Popen(['ssh','jinrong','cd 28182-history-11274-20261221 && python3 -c '+shlex.quote(EXPORT)],stdin=(d/'selection.json').open(),stdout=subprocess.PIPE) as proc:
     with tarfile.open(fileobj=proc.stdout,mode='r|gz') as tar:
      for entry in tar:
       assert entry.isfile() and (d/'archive'/entry.name).resolve().is_relative_to((d/'archive').resolve())
       dst=d/'archive'/entry.name
       dst.parent.mkdir(exist_ok=True,parents=True)
       data=tar.extractfile(entry).read()
       if dst.exists():assert dst.read_bytes()==data
       else:dst.write_bytes(data)
     assert proc.wait()==0

if __name__=='__main__':
    ROOT.mkdir(parents=True,exist_ok=True)
    if not (ROOT/'selection.json').exists():select(HOME)
    fetch(ROOT)
    prepare()

def verify_current():
    """Produce a safe input manifest without overwriting the original experiment."""
    from .merge_run import read,save,load,OUT
    deliveries=read(ROOT/'deliveries.json')
    target=ROOT/'verified'
    inputs=read(OUT/'pages.json')
    changed=read(ROOT/'clean/pages.json')
    jobs={}
    for k,p in deliveries.items():
        p.pop('fingerprint',None)
        w=load(p)
        assert w.answer and not set(t.split('/')[0] for t in w.index)&{'projects','workdir','trajectory.json','screening.json'}
        p['fingerprint']=w.digest
        if k not in inputs:continue
        assert p==changed.get(k,inputs[k])
        jobs[k]=p
        source=ROOT/'clean' if k in changed else OUT
        save(target/'rules'/(k+'.json'),read(OUT/'rules'/(k+'.json')))
        path=target/'runs'/k
        path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists():path.symlink_to(source/'runs'/k)
        assert path.resolve()==(source/'runs'/k).resolve()
    save(target/'deliveries.json',deliveries)
    save(target/'pages.json',jobs)
    save(target/'inputs.json',{k:p['path'] for k,p in jobs.items()})
    print(len(deliveries),len(jobs))
