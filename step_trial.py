"""Paired V1 experiments. No scores or artifacts in generation inputs."""
from concurrent.futures import ThreadPoolExecutor
import sys,time
import atomic
from atomic import ROOT,read,save
from v2.gateway import ask
D=ROOT/'evaluation/v2/steps'
F=D.parent/'five'
QS=['kline_04','kline_05','kline_extra_K02']
def generate(job):
    q,arm=job
    dest=D/arm/(q['id']+'.json')
    if dest.exists():return
    calls=[]
    def call(prompt,payload):
        if arm=='expert':
            doc=(ROOT.parent/'K线Rubrics管线金融建议.md').read_text()
            prompt+='\n以下五维知识仅用于检查题面适用项，不引入额外要求，仍须遵守上面的排除项和输出格式。\n'+doc[doc.index('## 2.1'):doc.index('## 3. ')]
        obj,meta=ask(atomic.MODEL,prompt,payload)
        calls.append(meta)
        return obj
    import types
    start=time.time()
    fn=types.FunctionType(atomic.generate.__code__,dict(vars(atomic),ask=call))
    rules=fn(q)
    save(dest,dict(query=q['query'],**rules,calls=calls,seconds=time.time()-start))
    print(dest,len(rules['objective']),flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(generate,[(q,a) for q in read(ROOT/'debug_set.json') if q['id'] in QS for a in ('base','expert')]))
