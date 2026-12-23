"""Review only query and candidate specifications before seeing artifacts."""
import time
from concurrent.futures import ThreadPoolExecutor
from .trial import load,BASE,SAMPLE,OUT,save
from .atoms import compile_atoms,ask,split

GUIDE="""你是验收范围复审员。返回JSON {"drop":[编号],"fix":[[编号,"新完整要求","证据"]],"add":[["规则ID",[片段编号],"陈述","read或action或visual或math","证据",0]]}。只按题面，不得添加披露、峰谷日期、颜色、数据来源、取数时间、单位、下载、强制副图、特定控件、拆股信息、解释公式等题面未要求的义务。未要求披露的内容只能核对已披露内容是否自洽。保留默认可读性、标注遮挡、悬停、逐日一致性等必要质量项。const中的指标另由程序裁决，删掉与它们重复的数值判定（特别是前复权计算、精度、概念和首收），但请确保独立保留'如披露因子变化日期、比例或算法，与实际逐日明细一致'的核验，不要求披露。独立操作与计算不要合并，保留全部字段和强制单位、不变量。仅可修改rows，编号从1开始。删除无依据条目，修改少量弱化的条目，避免额外限制或按同一错误多次扣分。"""

def run(k):
    name=k+'.json'
    for _ in range(100):
        if (BASE/'rules'/name).exists():break
        time.sleep(2)
    parent=load(OUT/'rules'/name)
    plan=load(sorted((BASE/'rules/drafts').glob('*-'+name))[-1])['plan']
    payload=dict(parts=split(parent['query']),rows=dict(enumerate(plan['rows'],1)),const=plan['metrics'])
    for n in range(3):
        edit,meta=ask('qwen4-max',GUIDE,payload)
        try:
            rows={i:list(x) for i,x in enumerate(plan['rows'],1)}
            for i,text,obs in edit['fix']:
                rows[int(i)][2],rows[int(i)][4]=text,obs
            for i in set(edit['drop']):del rows[int(i)]
            result=compile_atoms(parent,dict(plan,rows=list(rows.values())+edit['add']))
        except (ValueError,KeyError,TypeError) as e:
            payload.update(previous=edit,error=str(e))
            if n==2: raise
        else:
            save(BASE/'edits'/name,dict(edit=edit,**meta))
            save(BASE/'frozen'/name,result)
            print(k,len(result['items']),flush=True)
            return

if __name__=='__main__':
    with ThreadPoolExecutor(3) as p:list(p.map(run,SAMPLE))
