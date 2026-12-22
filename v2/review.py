"""Review with counterexamples. Only validated edits can be frozen."""
import argparse,json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from .generate import CAT, DESIGN, compile_spec, digest, save, split
from .gateway import ask, ROOT

CRITIC = DESIGN + """
你是独立审查员，改为只输出补丁 {"issues":["漏洞及反例"],"remove":[从1开始的原items行号],"add":[同格式替代或新增行],"questions":[]}。先独立读题，再质疑初稿，构造会漏判或误扣的交付，修复后只输出修改。删除无依据要求（如HTML不自动等于单文件离线、可核对不一定要导出、来源只诊断、不要强求展示算法）。检查窗口和切换前后不变量、隐含边界和公式。每个金融计算用math，写明复算输入、口径、公式。功能存在/字段/交互正确是客观项，visual只判可读性与遮挡，不能把功能缺失降为半分。图表至少检查V7可读，存在标注时查V6，浮窗查V8。不同动作分别测，同一缺陷只归一项。门控仅限题目主问题。原文没要求的美学偏好不扣。检查覆盖所有显式要求，避免凭空添加。"""


def review(path,model,out):
    old=json.loads(path.read_text())
    query=old['query']
    draft=json.loads(path.with_suffix('.trace.json').read_text())[-1]['draft']
    if compile_spec(query,draft)!=old:
        raise ValueError('draft mismatch')
    payload=dict(parts=split(query),draft=draft,catalog={k:v['statement'] for k,v in CAT.items()})
    log=[]
    for attempt in range(3):
        patch,meta=ask(model,CRITIC,payload)
        log.append(dict(patch=patch,**meta))
        save(out.with_suffix('.review.json'),log)
        try:
            drop=set(patch['remove'])
            if not drop<=set(range(1,len(draft['items'])+1)):
                raise ValueError('remove indices')
            rows=[r for i,r in enumerate(draft['items'],1) if i not in drop]+patch['add']
            spec=compile_spec(query,dict(draft,items=rows,questions=patch['questions']))
            if spec['questions']:
                raise ValueError('待确认 '+str(spec['questions']))
        except (KeyError,TypeError,AttributeError,ValueError) as e:
            payload.update(previous=patch,fix=str(e))
            if spec_unresolved(patch) or attempt==2:
                raise
        else:
            save(out,spec)
            return spec


def spec_unresolved(patch):
    return bool(patch.get('questions'))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--model',default='gemini-3.8-flash')
    p.add_argument('--out',type=Path,default=ROOT/'evaluation/v2/frozen')
    args=p.parse_args()
    def run(path):
        try:
            s=review(path,args.model,args.out/path.name)
            print(path.name,len(s['items']),flush=True)
            return True
        except Exception as e:
            print(path.name,type(e).__name__,str(e)[:100],flush=True)
            return False
    with ThreadPoolExecutor(4) as pool:
        jobs=[f for f in args.folder.glob('*.json') if not f.name.endswith('.trace.json')]
        raise SystemExit(int(not jobs or not all(list(pool.map(run,jobs)))))
