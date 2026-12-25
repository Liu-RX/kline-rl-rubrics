"""Run the integrated visual stage on frozen agent evidence, without labels."""
from .crossover import HOME,setup,read,save
from . import full_agent as api,restored
from concurrent.futures import ThreadPoolExecutor
import sys
DEST=HOME/'restored'

def run(key):
    api.worker.key,api.worker.seq=key,0
    if (api.home/'results'/(key+'.json')).exists():return
    if api.home.name=='old':
        task=read(api.OUT/'rules'/(key+'.json'))
        n=len(task['agentSpec']['objective'])
        task['objective']=read(api.OUT/'neon/results'/(key+'.json'))['rows'][:n]
        archive=api.OUT/'sprint-flash/probes'
        result=restored.frozen(api.ask,api.home,key,task,archive,api.jobs[key][0]/'geometry'/key)
        orig=read(archive/(key+'.json'))
        first=read(api.home/'probes'/(key+'.json'))
        assert first['rules']==orig['rules'] and first['shots']==orig['shots'],key
    else:
        page=read(HOME/'manifest.json')[key]
        task=read(HOME/'B/rules'/(page['q']+'.json'))
        n=len(task['agentSpec']['objective'])
        obj=read(HOME/'results'/('B'+key+'.json'))['rows'][:n]
        result=restored.live(api.ask,api.home,key,task['query'],task['agentSpec']['subjective'],
                             obj,HOME/'runs'/('B'+key),page['path'])
    save(api.home/'results'/(key+'.json'),result)
    print('done',key,len(result['rules']),len(result['checks']))

def evaluate(mode):
    assert mode in ('old','new')
    api.model='gemini-3.8-flash'
    api.home=DEST/mode
    api.client=setup()
    keys='h03 n11 n04 h09 h17 h18'.split() if mode=='old' else list(read(HOME/'manifest.json'))
    with ThreadPoolExecutor(5) as pool:list(pool.map(run,keys))

if __name__=='__main__':evaluate(sys.argv[1])
