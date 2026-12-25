"""Stream verified private archive volumes; retain only selected local web assets."""
import csv,hashlib,subprocess,tarfile,os,time,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Thread
from huggingface_hub import hf_hub_url,get_token
from huggingface_hub.utils import get_session
ROOT=Path(__file__).resolve().parents[2]
HOME=ROOT/'evaluation/v2/qc/pair33'
REV='c1fc8890ed2ab2d03dca1ec107a912ceab1a9009'
REPO='rxliu-phys/28182-history-11274-20261221'
CACHE=Path.home()/'.cache/huggingface/hub/datasets--rxliu-phys--28182-history-11274-20261221/snapshots'/REV
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as fp:
        while buf:=fp.read(1024*1024):h.update(buf)
    return h.hexdigest()

def fetch(line):
    sha,name=line.split()
    path=HOME/name
    if path.exists() and digest(path)==sha:return path
    url=hf_hub_url(REPO,name,repo_type='dataset',revision=REV)
    for retry in range(12):
        try:
            offset=path.stat().st_size if path.exists() else 0
            with get_session().get(url,headers={'Authorization':'Bearer '+get_token(),'Range':f'bytes={offset}-'},stream=True,timeout=60) as r:
                if r.status_code not in (200,206):
                    if r.status_code==416:path.unlink(missing_ok=True)
                    raise ValueError(r.status_code)
                with path.open('ab' if r.status_code==206 else 'wb') as fp:
                    for buf in r.iter_content(1024*1024):fp.write(buf)
            if digest(path)==sha:return path
            path.unlink()
            raise ValueError('hash')
        except Exception as exc:
            print(name,type(exc).__name__,retry,flush=True)
            time.sleep(min(6,2+retry))
    raise RuntimeError(name)
def run():
    HOME.mkdir(exist_ok=True,parents=True)
    ids={r[k] for r in csv.DictReader((ROOT.parent/'同题视觉差异候选.csv').open(encoding='utf-8-sig')) for k in ('pass_id','fail_id')}
    lines=(CACHE/'parts.sha256').read_text().splitlines()
    z=subprocess.Popen(['zstd','-dc'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    errors=[]
    def send():
        try:
            with ThreadPoolExecutor(4) as ex:
                tasks={}
                for i,line in enumerate(lines):
                    for j in range(i,min(i+4,len(lines))):
                        if j not in tasks:tasks[j]=ex.submit(fetch,lines[j])
                    path=tasks[i].result()
                    with path.open('rb') as f:
                        while data:=f.read(1024*1024):z.stdin.write(data)
                    path.unlink()
                    print('consumed',i,flush=True)
        except Exception as exc:errors.append(exc)
        finally:z.stdin.close()
    thread=Thread(target=send);thread.start()
    with tarfile.open(fileobj=z.stdout,mode='r|',bufsize=1024*1024) as tar:
        for m in tar:
            parts=Path(m.name).parts
            if not m.isfile() or 'samples' not in parts or '..' in parts:continue
            rel=parts[parts.index('samples')+1:]
            if len(rel)<2 or rel[0] not in ids:continue
            dest=HOME/'samples'/Path(*rel)
            if rel[1]!='query.txt' and not (rel[1]=='artifacts' and dest.suffix.lower() in ('.html','.htm','.js','.json','.css','.svg','.png','.jpg','.woff2','.csv')):continue
            if m.size>50_000_000:continue
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(tar.extractfile(m).read())
            if dest.suffix in ('.html','.htm'):print('html',rel[0],flush=True)
    while z.stdout.read(1024*1024):pass
    thread.join()
    if errors:raise errors[0]
    assert z.wait()==0
if __name__=='__main__':run()
