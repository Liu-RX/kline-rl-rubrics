"""Run the actual standalone impact entry on fresh browser contexts. Join labels later."""
from .impact_replay import inputs,HOME,read,save,inspect
from concurrent.futures import ThreadPoolExecutor
import sys
OUT=HOME/'p0'
def jobs():
    return {**inputs(),**read(HOME/'real50/pages.json')}
def main(stage,keys):
    pages=jobs()
    def one(k):
        folder=OUT/stage/k
        p=pages[k]
        result=inspect(p['path'],p['query'],folder)
        save(folder/'result.json',result)
        print(k,[(a['code'],a['level']) for a in result['findings']],result.get('error','')[:90],flush=True)
    with ThreadPoolExecutor(6) as pool:list(pool.map(one,keys or pages))
if __name__=='__main__':main(sys.argv[1],sys.argv[2:])
