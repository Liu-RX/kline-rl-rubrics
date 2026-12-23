"""Review with counterexamples. Only validated edits can be frozen."""
import argparse,json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from .generate import CAT, DESIGN, compile_spec, digest, save, split
from .gateway import ask, ROOT

CRITIC = DESIGN + """
你是独立审查员，改为只输出补丁 {"issues":["漏洞及反例"],"remove":[从1开始的原items行号],"add":[同格式替代或新增行],"questions":[]}。先独立读题，再质疑初稿，构造会漏判或误扣的交付，修复后只输出修改。删除无依据要求（如HTML不自动等于单文件离线、可核对不一定要导出、来源只诊断、不要强求展示算法）。检查窗口和切换前后不变量、隐含边界和公式。每个金融计算用math，写明复算输入、口径、公式。功能存在/字段/交互正确是客观项，visual只判可读性与遮挡，不能把功能缺失降为半分。图表至少检查V7可读，存在标注时查V6，浮窗查V8。不同动作分别测，同一缺陷只归一项。门控仅限题目主问题。原文没要求的美学偏好不扣。
逐个提取研究目的/问句并检查单独可评分的分析结论和定量证据，不能被展示数据替代。逐一检查所有状态下浮窗字段(含聚合周期的日期范围)、主图和明细数据正确性。仅来源追溯可用trace。不得指定题面未指定的控件、差值方向、表头样式。重要操作逐项分离。不得将用户准备自行决策的背景强制变成荐股要求。首末收盘收益与窗前昨收收益分开，不能任选，若二者分列须核验要求的口径。严格按用户指定的触发动作区分点击某日与悬停某日，V2不要写成二选一。最高/最低价不能放宽到最高/最低收盘。时间以原始任务为锚而非评测当天。未要求披露复权算法时不可凭空增加展示义务。题目允许在最终答复/附件给出分析时明确允许，缺少相应输入不是失败。V7覆盖默认视口文字、轴标签与边缘裁切；V8按题面动作检查重复浮窗、遮挡和越界。检查覆盖所有显式要求，避免凭空添加。"""


def normalize(rows):
    result=[]
    for ref,ids,term,kind,need,gate in rows:
        if kind=='trace' and ref not in ('F2','K3'):
            kind='read'
        if ref=='V2':
            kind='action'
        if ref in ('V1','V4','V5','V10') and kind=='visual':
            kind='action' if ref=='V10' else 'read'
        if ref.startswith('M') and ref[1:].isdigit():
            kind='math'
            gate=1
        if ref=='F10':
            gate=1
        if ref=='F9':
            kind='read'
        result.append([ref,ids,term,kind,need,gate])
    for trigger,target,term in [
        ('V5','V6','常驻标注不遮挡蜡烛实体或影线，按实际读图影响分级'),
        ('V2','V8','触发后浮窗无重复、可读，不溢出或遮盖关键信息')]:
        refs={r[0]:r[1] for r in result}
        if trigger in refs and target not in refs:
            result.append([target,refs[trigger],term,'visual','对应状态的图表截图',0])
    return result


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
            rows=normalize(rows)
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
