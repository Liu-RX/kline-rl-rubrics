"""Capture same-query Pangu replicas independently of labels and judge results."""
from .capture import capture
from .sample import D,ROOT,read,save
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

HOME=D/'paired'
def delivery_root():
    folder=next(ROOT.parent.glob('pangu_stage2_kline_delivery_*'),None)
    if folder is None:
        raise FileNotFoundError('Paired replay requires ../pangu_stage2_kline_delivery_*')
    return folder

V1=ROOT/'evaluation/agent'
PILOT=('kline_04','kline_05','kline_extra_K02')
EXPAND=('kline_09','kline_extra_K03','kline_07')
KEYS=[f'{q}__r{i:02}' for q in PILOT+EXPAND for i in range(1,5)]

def page(k):
    folder=delivery_root()/'tasks'/k/'workspace'
    return next(folder/f for f in read(folder/'delivery.json')['files'] if f.lower().endswith('.html'))

def run(k):
    folder=HOME/'geometry'/k
    for sweep,name in [(False,'frames'),(True,'sweep')]:
        if not (folder/(name+'.json')).exists():
            capture(k,geometry=True,base=HOME,sweep=sweep)
    print('ready',k,flush=True)

if __name__=='__main__':
    save(HOME/'inputs.json',{k:str(page(k)) for k in KEYS})
    with ThreadPoolExecutor(5) as pool:list(pool.map(run,sys.argv[1:] or KEYS))
