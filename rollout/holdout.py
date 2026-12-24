"""Frozen holdout. Replica R/S use identical specs, with independent runs and review caches."""
import argparse,shutil,subprocess,time,fcntl
from concurrent.futures import ThreadPoolExecutor
from .experiment import ROOT,DATA,QUESTIONS,MODEL,IMAGE,HOST,prepare,load,write,run
HOME=ROOT/'evaluation/v2/holdout'
QS=sorted(p.stem for p in (ROOT/'evaluation/p0/spec').glob('*.json') if p.stem not in QUESTIONS)

def freeze():
    for q in QS:
        spec=load(ROOT/'evaluation/p0/spec'/f'{q}.json')
        query=(DATA/'queries'/f'{q}.txt').read_text().strip()
        for n in range(1,6):
            key=f'{q}__r{n:02d}'
            dest=HOME/'B'/key
            if not (dest/'spec.json').exists():
                prepare(DATA/'tasks'/key/'workspace',query,spec,dest,MODEL,IMAGE)
                s=load(dest/'spec.json')
                s['name']='judge-'+key
                lines=s['prompt'].splitlines()
                lines[2]='根据题意自主测试交互、检查操作后画面、实际下载内容和计算结果，记录实际尝试的入口、动作及前后状态。'
                lines[0]+=' 合并脚本取证，勿打印大量文本。先复制 submission 到 /app/preview，原生截图仅在副本上运行，保护原始交付。'
                lines[-1]+=' visual=false 一律只能给0或1，包括 V 维。理由限35字。写完立即结束。'
                s['prompt']='\n'.join(lines)
                write(dest/'spec.json',s)
            if n<=2:
                for arm in 'RS':
                    folder=HOME/arm/key
                    if not folder.exists():shutil.copytree(dest,folder,ignore=shutil.ignore_patterns('*.lock','done','runs'))
    print('frozen',len(QS),flush=True)

def launch(workers,only):
    def one(d):
        key='/'.join(d.parts[-2:])
        if only and key not in only:return
        with (d/'job.lock').open('a') as f:
            try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:return
            if not only and (d/'done').exists():return
            print('start',key,time.ctime(),flush=True)
            for attempt in range(2):
                try:
                    run(HOST,'holdout/'+key,MODEL,True)
                    (d/'done').touch()
                    print('finished',key,time.ctime(),flush=True)
                    return
                except subprocess.CalledProcessError as e:
                    if e.returncode!=255:break
                    time.sleep(3)
            print('failed',key,flush=True)
    jobs=sorted(HOME.glob('[BRS]/k*'),key=lambda d:(d.parent.name,d.name[-2:],d.name))
    with ThreadPoolExecutor(workers) as pool:list(pool.map(one,jobs))

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--freeze',action='store_true')
    ap.add_argument('--workers',type=int,default=15)
    ap.add_argument('--only',nargs='+')
    opt=ap.parse_args()
    if opt.freeze:freeze()
    else:launch(opt.workers,opt.only)
