"""Paired standalone archive evaluation. One process per model, no labels as inputs."""
from .chart_runtime import offline
from .full_specs import OUT, D, ROOT, read, save, samples
from experiments.human import judge as archive
import kline.agent.agent_run as ar, kline.agent.agent_selfcheck as sc
from kline.generation.generate_kline_rubrics_llm import Services, object_text
from playwright.sync_api import sync_playwright
from concurrent.futures import ThreadPoolExecutor
from threading import local
import sys,json,base64,time,hashlib,traceback,os
from urllib.parse import urlsplit,unquote
from pathlib import Path

from collections.abc import Mapping
from functools import cached_property

class ArchiveJobs(Mapping):
    # Only the legacy replay uses these local manifests. Other judges share this module.
    @cached_property
    def records(self):
        return {k:(b,p.resolve()) for k,b,p in samples()}

    def __iter__(self):
        return iter(self.records)

    def __len__(self):
        return len(self.records)

    def __getitem__(self,key):
        return self.records[key]

jobs=ArchiveJobs()
worker=local()
ui=ThreadPoolExecutor(1)
engine=None

def start():
    global engine, pw
    pw=sync_playwright().start()
    engine=pw.chromium.launch()
def stop():
    engine.close()
    pw.stop()

class Live(archive.Archive):
    def browser(self,c):
        return ui.submit(self.action,c).result()
    def action(self,c):
        if self.page is None:
            p=engine.new_page(offline=True,service_workers='block',viewport=dict(width=1440,height=900))
            self.page=p
            def route(r):
                u=urlsplit(r.request.url)
                if u.scheme=='file' and not u.netloc and Path(unquote(u.path)).resolve() in self.w.paths.values():
                    return r.continue_()
                for v,name in [('5.5.0','echarts.min.js'),('5.5.1','echarts-5.5.1.min.js')]:
                    if r.request.url==f'https://cdn.jsdelivr.net/npm/echarts@{v}/dist/echarts.min.js':
                        return r.fulfill(path=D/name,content_type='application/javascript')
                return offline(r)
            from kline.scoring.collect_kline_evidence import CANVAS_AUDIT
            p.context.route('**/*',route)
            p.add_init_script('('+CANVAS_AUDIT+')()')
            p.set_default_timeout(3200)
            p.goto(self.path.as_uri(),timeout=15000)
            p.wait_for_timeout(750)
        return super().browser(c)
    def close(self):
        if self.page is not None:
            ui.submit(lambda:self.page.close()).result()
            self.page=None
    def use(self,c):
        if c['tool']=='verify':
            result=super().use(c)
            result['observations']=read(jobs[self.t][0]/'review/slider'/f'{self.t}.json')['browser']
            return result
        if c['tool']=='frame':
            shot=c['shot']
            if not shot.isidentifier():raise ValueError('invalid frame')
            source=jobs[self.t][0]/'instrumented'/self.t/(shot+'.jpg')
            name=f'E{len(self.log)+1}.jpg'
            (self.folder/name).write_bytes(source.read_bytes())
            self.images.append(name)
            return dict(image=name,state=shot)
        return super().use(c)

reasoning_effort='low'

def ask(prompt,payload,images=()):
    content=[dict(type='text',text=json.dumps(payload,ensure_ascii=False))]
    for name,data in images:
        typ='jpeg' if data.startswith(b'\xff\xd8') else 'png'
        url='data:image/'+typ+';base64,'+base64.b64encode(data).decode()
        content.extend([dict(type='text',text=name),dict(type='image_url',image_url=dict(url=url))])
    body=dict(model=model,messages=[dict(role='system',content=prompt),dict(role='user',content=content)],
              temperature=0,max_tokens=int(os.environ.get('QC_OUTPUT_LIMIT','32768')),reasoning_effort=reasoning_effort,response_format=dict(type='json_object'))
    st=time.time()
    key=worker.key
    worker.seq+=1
    print(key,'request',worker.seq,len(images),flush=True)
    try:
        with client.open_request(client.model_base.rstrip('/')+'/v1/chat/completions',client.model_key,body,int(os.environ.get("QC_REQUEST_TIMEOUT","480"))) as resp:
            reply=json.load(resp)
        choice=reply['choices'][0]
        if reply['model']!=model:raise ValueError('model mismatch')
        if choice.get('finish_reason')=='length':
            print(key,'truncated',reply.get('usage',{}).get('completion_tokens'),flush=True)
            raise ValueError('truncated')
        ans=object_text(choice['message']['content'])
        save(home/'runs'/key/'calls'/f'{time.time_ns()}.json',dict(model=model,effort=reasoning_effort,seconds=time.time()-st,
             usage=reply.get('usage'),answer=ans))
        return ans
    except Exception as ex:
        print(key,'error',type(ex).__name__,getattr(ex,'code',None),flush=True)
        time.sleep(4)
        raise

def score(key):
    worker.key,worker.seq=key,0
    try:
        spec=OUT/'rules'/f'{key}.json'
        if not spec.exists():return
        q=read(spec)
        job=q,dict(run_id=key,pages=[jobs[key][1].name])
        folder=home/'runs'/key
        if ar.run(job):return
        sc.challenge(job)
        d=read(folder/'decision.json')
        verify=read(folder/'self.json')
        rows=[[*row,'decision'] for row in d['rows']]
        for i,(why,e) in verify['findings'].items():
            rows[int(i)-1]=[0,why,e,'self']
        save(home/'results'/f'{key}.json',dict(model=model,terms=d['terms'],rows=rows,
             score=sum(x[0] for x in rows)/len(rows),spec=hashlib.sha256(spec.read_bytes()).hexdigest()))
        print(key,'finished',flush=True)
    except Exception:traceback.print_exc()

if __name__=='__main__':
    arm=sys.argv[1]
    model,cfg={'flash':('gemini-3.8-flash','model_config'),'neon':('gemini-4-neon','gemini_model_config')}[arm]
    home=OUT/arm
    config=dict(x.strip().split('=',1) for x in (ROOT.parent/cfg).read_text(encoding='utf-8-sig').splitlines() if x.strip().startswith('model_'))
    client=Services(config['model_url'].rstrip('/'),config['model_key'],'','')
    archive.D=home
    mapping={k:str(p) for k,(b,p) in jobs.items()}
    if not (home/'inputs.json').exists() or read(home/'inputs.json')!=mapping:
        save(home/'inputs.json',mapping)
    if len(sys.argv)>3 and sys.argv[3]=='late':
        cutoff=(home/'inputs.json').stat().st_mtime
        def selected(k):
            f=OUT/'rules'/f'{k}.json'
            return f.exists() and f.stat().st_mtime>cutoff
    else:
        def selected(k):
            return len(sys.argv)<4 or k.startswith(sys.argv[3])
    ar.atomic.MODEL=model
    for m in ar,sc:
        m.HOME=home
        m.Harness=Live
        m.ask=ask
    note=' 仅核验归档交付。缺行情缓存、最终回复、时点不能证明未作答或造假，不凭知识截止日期推断；未发现具体反证不扣。所有扣分逐条写明状态、对象、具体读数和失败现象，同一根因只扣一次。'
    ar.GUIDE=ar.GUIDE[:ar.GUIDE.index('verify()取')]+'''verify()列出文件与独立浏览器实测 observations，线索不可直接扣分。frame(shot)查看其中指定的截图名，独立于实时浏览器，也可查看 priceL、priceR、volL、volR、wheel0、panRest、narrow。根据需要补查。''' + ar.GUIDE[ar.GUIDE.index('以下工具真实操作'):]+note+' 视觉只引用visualAllowedIds内的截图编号。'
    sc.DECIDE+=note
    ui.submit(start).result()
    try:
        keys=[k for k in jobs if selected(k) and not (home/'results'/f'{k}.json').exists() and (OUT/'rules'/f'{k}.json').exists()]
        with ThreadPoolExecutor(int(sys.argv[2])) as pool:
            scheduled=set()
            while True:
                for k in keys:
                    if k not in scheduled:
                        pool.submit(score,k)
                        scheduled.add(k)
                if len(sys.argv)<5 or not (OUT/'generating').exists():break
                time.sleep(20)
                keys=[k for k in jobs if selected(k) and (OUT/'rules'/f'{k}.json').exists()
                      and not (home/'results'/f'{k}.json').exists()]
    finally:
        ui.submit(stop).result()
