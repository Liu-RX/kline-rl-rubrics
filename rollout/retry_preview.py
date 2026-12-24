"""Isolate native screenshot output on rejected-only jobs. Do not change submitted data."""
from .holdout import HOME,HOST,load,write,launch
from concurrent.futures import ThreadPoolExecutor
import time,subprocess,fcntl

def stage(d):
    key='/'.join(d.parts[-2:])
    dest='lrx/finance/holdout/'+key
    s=load(d/'spec.json')
    s['inputs'].append('preview')
    s['prompt']=s['prompt'].replace('用 /app/submission 下的绝对路径','只能用 /app/preview 下的绝对路径，已预置相同副本').replace('先复制 submission 到 /app/preview','已复制 submission 到 /app/preview')
    s['prompt']+='\n禁止浏览器打开 submission 下的文件，所有浏览器实测只在预置的 /app/preview 下执行，避免同名截图写坏提交。'
    write(d/'preview.json',s)
    subprocess.run(['rsync','-az',str(d/'preview.json'),HOST+':'+dest+'/preview.json'],check=True)
    subprocess.run(['ssh',HOST,'cd ~/'+dest+' && cp -n spec.json frozen.json && mkdir -p preview && cp -R submission/. preview/ && cp preview.json spec.json'],check=True)
    (d/'staged').touch()
    print('staged',key,flush=True)

def watch():
    pending=set()
    with ThreadPoolExecutor(4) as pool:
        while True:
            valid=0
            for d in sorted(HOME.glob('[BRS]/k*')):
                key='/'.join(d.parts[-2:])
                audits=[load(p) for p in (HOME/'verified'/key).glob('*/audit.json')]
                if not audits:continue
                if any('invalid' not in a for a in audits):
                    valid+=1
                    continue
                with (d/'job.lock').open('a') as lock:
                    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    except BlockingIOError:continue
                    if not (d/'staged').exists():
                        try:stage(d)
                        except subprocess.CalledProcessError:continue
                if 3<=len(audits)<5 and (key,len(audits)) not in pending:
                    pending.add((key,len(audits)))
                    pool.submit(launch,1,[key])
            if valid==72:return
            time.sleep(24)

if __name__=='__main__':watch()
