"""Incrementally augment the frozen V1 generator output, without seeing any delivery."""
from concurrent.futures import ThreadPoolExecutor
from .experiment import OUT,DATA,ROOT,MODEL,QUESTIONS,load,write
from v2.gateway import ask
from v2.generate import CAT

GUIDE="""你是金融质检规则编辑，只读 query、V1 已生成的规则和专家五维通用目录。保留全部已有规则。先将每条已有规则映射到最接近的主维度规则编号，目录无对应可用+F/+B/+K/+M/+V，顺序不能变。再检查是否遗漏用户明确要求或任务必需的独立金融正确性检查。只为真正缺口新增可证伪、具体、单一的客观判据，能描述一个通过全部既有规则却该项失败的反例才新增。没有缺口可为空。不重复奖励、不同阈值不重复扣分；悬停同类字段、逐日明细同类字段分组，不能为单一字段新增条目；已要求的同一操作或同一数值正确性不另拆验收动作。不能增加指定布局、额外功能、来源/时间/检索/引用、外部行情核验和未要求的计算。忽略目录中不适用部分。不得按五维凑数。输出 JSON {"mapping":["F1",...],"extra":[{"ref":"M1","statement":"独立判据","quote":"原题连续短语","counterexample":"遗漏反例"}]}。"""

def generate(q):
    target=OUT/'rules'/f'{q}.json'
    if target.exists():return
    v1=load(ROOT/'evaluation/p0/spec'/target.name)
    query=(DATA/'queries'/f'{q}.txt').read_text().strip()
    items=v1['objective']+v1['subjective']
    allowed=set(CAT)|set('+'+k for k in 'FBKMV')
    payload=dict(query=query,existing={n:s for n,s in enumerate(items,1)},catalog={k:v['statement'] for k,v in CAT.items()})
    attempts=[]
    for _ in range(3):
        res,meta=ask(MODEL,GUIDE,payload)
        attempts.append(meta)
        try:
            mapping=res['mapping']
            assert len(mapping)==len(items) and set(mapping)<=allowed
            added=[r['statement'].strip() for r in res['extra']]
            assert all(r['ref'] in CAT and r['quote'] and r['quote'] in query and r['counterexample'] for r in res['extra'])
            assert all(added) and len(set(added)-set(items))==len(added)
            n=len(v1['objective'])
            write(target,dict(objective=items[:n]+added,subjective=items[n:],refs=mapping[:n]+[r['ref'] for r in res['extra']]+mapping[n:],
                              v1_ids=list(range(1,n+1))+[None]*len(added)+list(range(n+1,len(items)+1)),audit=res['extra'],calls=attempts))
            print(q,len(items),len(added),flush=True)
            return
        except (AssertionError,KeyError,TypeError):
            payload['retry']=f'mapping必须恰有{len(items)}项，extra必须用真实目录编号，quote需连续逐字。'
    raise ValueError(q)

if __name__=='__main__':
    (OUT/'rules').mkdir(exist_ok=True)
    with ThreadPoolExecutor(5) as pool:list(pool.map(generate,QUESTIONS))
