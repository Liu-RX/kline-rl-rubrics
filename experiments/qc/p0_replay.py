"""Run the actual standalone impact entry on fresh browser contexts. Join labels later."""
from .impact_replay import inputs,HOME,read,save,inspect
from concurrent.futures import ThreadPoolExecutor
import sys
OUT=HOME/'p0'
def jobs():
    return {**inputs(),**read(HOME/'real50/pages.json')}
def main(stage,keys):
    pages=jobs()
    use_model=stage.startswith('fallback') or stage=='combined'
    if use_model:
        from .eight_run import configure,api
        configure()
        api.home=OUT/stage
    def one(k):
        folder=OUT/stage/k
        p=pages[k]
        if use_model:api.worker.key,api.worker.seq=k,0
        result=inspect(p['path'],p['query'],folder,ask=api.ask if use_model else None)
        save(folder/'result.json',result)
        print(k,[(a['code'],a['level']) for a in result['findings']],result.get('error','')[:90],flush=True)
    with ThreadPoolExecutor(6) as pool:list(pool.map(one,keys or pages))
if __name__=='__main__':main(sys.argv[1],sys.argv[2:])
