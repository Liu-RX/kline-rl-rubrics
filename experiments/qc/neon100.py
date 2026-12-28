"""Matched screenshot replay on the frozen 100. No annotations in inference."""
import base64, hashlib, json, random, sys, time
from concurrent.futures import ThreadPoolExecutor
from .judge import ROOT, PROMPT, Services, object_text, probes, read, save
from .fresh_run import D

OUT=D/'neon_high'
PAGES=read(D/'pages.json')
ARMS={'neon':('gemini-4-neon','high','gemini_model_config'),
      'flash':('gemini-3.8-flash','low','model_config')}
INFO="""base-full 默认，hover0/1/2-full 在不同位置悬停，zoom 放大，pan0/1 放大后先右再左平移，drag1/28 同起终点不同步数，zoom/pan/drag 是局部图勿误认页面截断。另有 volume 量图区、bottom 底部、narrow 窄屏。按对象和状态分开，核对原图和多处悬停是否持续遮盖连续走势、量柱或重要标记，检查操作后区间和数值是否真的改变、单位换算与题面缺项。若证据不足不要猜测。"""

def frames(k):
    folder=D/'supplemental/B'/k
    geo=D/'visual/browser'/k/'geometry'/k
    paths=[folder/(n+'.jpg') for n in ('base-full','hover0-full','hover1-full','hover2-full','zoom','pan0','pan1','drag1','drag28')]
    paths.extend(geo/(n+'.jpg') for n in ('volume','bottom','narrow'))
    return [p for p in paths if p.exists()]

def run(arm):
    model,effort,cfg=ARMS[arm]
    c=dict(l.strip().split('=',1) for l in (ROOT.parent/cfg).read_text(encoding='utf-8-sig').splitlines() if l.startswith('model_'))
    client=Services(c['model_url'].rstrip('/'),c['model_key'],'','')
    def one(k):
        start=time.monotonic()
        dest=OUT/arm/(k+'.json')
        if dest.exists():return True
        q=PAGES[k]['query']
        content=[dict(type='text',text=json.dumps(dict(query=q,rules=probes(q),actions=INFO),ensure_ascii=False))]
        for p in frames(k):
            content.extend([dict(type='text',text=p.stem),dict(type='image_url',image_url=dict(url='data:image/jpeg;base64,'+base64.b64encode(p.read_bytes()).decode()))])
        messages=[dict(role='system',content=PROMPT),dict(role='user',content=content)]
        digest=hashlib.sha256(json.dumps(messages).encode()).hexdigest()
        limit=32768
        for attempt in range(5):
            log=dict(model=model,effort=effort,limit=limit,attempt=attempt+1,digest=digest)
            try:
                body=dict(model=model,messages=messages,temperature=0,reasoning_effort=effort,max_tokens=limit,response_format=dict(type='json_object'))
                with client.open_request(client.model_base.rstrip('/')+'/v1/chat/completions',client.model_key,body,900 if arm=='neon' else 150) as r:
                    d=json.load(r)
                assert d['model']==model
                choice=d['choices'][0]
                log.update(usage=d.get('usage',{}),finish=choice.get('finish_reason'))
                if log['finish']=='length' or not choice['message'].get('content'):
                    limit=65536
                    raise ValueError('incomplete')
                items=object_text(choice['message']['content'])['findings']
                assert isinstance(items,list) and all(x['id'] in list('CAOEIRDU') and x['shot'] and x['why'] for x in items)
                save(dest,dict(log,seconds=time.monotonic()-start,findings=items))
                print('done',k,attempt+1,len(items),flush=True)
                return True
            except Exception as exc:
                log.update(error=type(exc).__name__,code=getattr(exc,'code',None))
                save(OUT/'errors'/arm/k/f'{time.time_ns()}.json',log)
                print('retry',k,attempt+1,log['error'],log['code'],log.get('finish'),flush=True)
                time.sleep(random.uniform(1,3)*2**attempt)
        return False
    with ThreadPoolExecutor(100) as pool:
        ok=list(pool.map(one,PAGES))
    if not all(ok):raise RuntimeError('partial batch')
if __name__=='__main__':run(sys.argv[1])
