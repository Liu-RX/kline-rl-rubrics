"""Batch entry point. Only blind files enter the child processes."""
import argparse,json,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
from .jinrong import BASE


def run(stage,split,key,budget):
    trial=BASE/stage
    artifact=BASE/'blind'/key
    out=trial/'runs'/key
    spec=trial/'final'/(key+'.json')
    args=[sys.executable,'-m','v2.judge',str(spec),str(artifact/'page.html'),str(out),
          '--budget',str(budget),'--trace',str(artifact/'trace.json')]
    market=artifact/'market.csv'
    if market.exists():
        args+=['--market',str(market)]
    print('start',key,flush=True)
    proc=subprocess.run(args,capture_output=True,text=True)
    print(split,key,proc.returncode,proc.stdout[-200:],proc.stderr[-250:],flush=True)
    return proc.returncode


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage')
    parser.add_argument('split',choices=['dev','holdout'])
    parser.add_argument('--budget',type=int,default=6)
    parser.add_argument('--workers',type=int,default=4)
    a=parser.parse_args()
    keys=[q['id'] for q in json.loads((BASE/(a.split+'.json')).read_text())]
    with ThreadPoolExecutor(a.workers) as pool:
        raise SystemExit(max(pool.map(lambda k:run(a.stage,a.split,k,a.budget),keys)))
