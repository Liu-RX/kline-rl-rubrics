"""Collect independent Rollcraft attempts. Retry rejected outputs without looking at scores."""
import subprocess,time,sys
from concurrent.futures import ThreadPoolExecutor
from .holdout import HOME,HOST,load,launch

def sync(images=False):
    subprocess.run(['ssh',HOST,'cd ~/lrx/finance && host/bin/python -m rollout.collect holdout'],stdout=subprocess.DEVNULL,check=True)
    target=HOME/'verified'
    target.mkdir(exist_ok=True)
    subprocess.run(['rsync','-az',*([] if images else ['--exclude=*.png']),HOST+':lrx/finance/holdout/verified/',str(target)+'/'],check=True)

def watch():
    pending={}
    with ThreadPoolExecutor(3) as pool:
        while True:
            try:sync()
            except subprocess.CalledProcessError:
                time.sleep(30)
                continue
            counts=[]
            for a in 'BRS':
                total=0
                for case in sorted((HOME/a).glob('k*')):
                    key=a+'/'+case.name
                    seen=[load(p) for p in sorted((HOME/'verified'/key).glob('*/audit.json'))]
                    if any('invalid' not in r for r in seen):
                        total+=1
                        continue
                    if not seen or len(seen)>=3 or (key,len(seen)) in pending:continue
                    print('replay',key,len(seen),seen[-1]['invalid'][:70],flush=True)
                    pending[key,len(seen)]=pool.submit(launch,1,[key])
                counts.append(total)
            print(time.ctime(),counts,flush=True)
            if counts==[40,16,16]:break
            time.sleep(45)
    sync(True)

if __name__=='__main__':
    if '--watch' in sys.argv:watch()
    else:sync(True)
