"""Bind expert checks to existing owners before adding independent obligations."""
from .expert import CAT,OUT,ROOT,QUESTIONS,MODEL,DATA,ask,load,write,ThreadPoolExecutor

PROMPT="""你是独立金融评分规则审查员。仅使用题面、V1静态判据和专家规则库，不看产物。编辑已有增量草稿。输出JSON {"clarify":[[原有客观编号,"单句核验说明"]],"add":[["专家编号","新独立客观项","逐字题面短语","漏项反例"]],"excluded":["舍弃理由"]}。
保留所有V1判据，已有的字段、极值、日期、指标计算和联动只可clarify核验方法，不得拆出第二个得分点。对专家五维内适用项补上实际有帮助的查验方法，例如按当前口径验证数据、按展示精度或操作前后验证一致性，不改判分对象，不强制工具或固定位置。只补短句，不重复原条文。只在用户确实要求独立结果而V1所有规则均未覆盖时add，题面精确引用。检查明确的对比方式或交付缺口。严禁补充任何来源、检索、时间戳、引用查验要求。排除对题意以外单位、布局、颜色、展示内容、精度位数的硬性规定，不得把正常缩写当错误。不得仅为增加数量加条目，允许add为空。"""
def review(q):
    name=q+'.json'
    src=load(OUT/'rules'/name)
    dest=OUT/'expert'/name
    if dest.exists():return
    query=(DATA/'queries'/(q+'.txt')).read_text().strip()
    v1=load(ROOT/'evaluation/p0/spec'/name)
    n=len(v1['objective'])
    payload=dict(query=query,objective=dict(enumerate(v1['objective'],1)),visual=v1['subjective'],proposals=src['audit'],
                 catalog={k:r['statement'] for k,r in CAT.items()})
    calls=src['calls'][:]
    for _ in range(3):
        r,m=ask(MODEL,PROMPT,payload)
        calls.append(m)
        write(OUT/'reviews'/(q+'-'+str(len(calls))+'.json'),dict(result=r,meta=m))
        try:
            bind={int(i):text for i,text in r['clarify']}
            assert len(bind)==len(r['clarify']) and all(type(i)==int and 1<=i<=n and s for i,s in bind.items())
            extra=r['add']
            assert all(ref in CAT and text and quote and quote in query and example for ref,text,quote,example in extra)
            assert all(not any(k in s for k in ('数据来源','取数时间','引用链接','检索路径')) for s in list(bind.values())+[a[1] for a in extra])
            break
        except (ValueError,TypeError,KeyError,AssertionError):payload['retry']='按规定格式。编号为整数且不重复，引用必须是原文连续短语，去掉来源核查。'
    else:raise ValueError(q)
    base=[s+('。核验时'+bind[i] if i in bind else '') for i,s in enumerate(v1['objective'],1)]
    refs=[ref for ref,idx in zip(src['refs'],src['v1_ids']) if idx]
    total=n+len(v1['subjective'])
    write(dest,dict(objective=base+[x[1] for x in extra],subjective=v1['subjective'],audit=r,
                    refs=refs[:n]+[x[0] for x in extra]+refs[n:],
                    v1_ids=list(range(1,n+1))+[None]*len(extra)+list(range(n+1,total+1)),calls=calls))
    print(q,len(bind),len(extra),flush=True)


if __name__=='__main__':
    (OUT/'reviews').mkdir(exist_ok=True)
    (OUT/'expert').mkdir(exist_ok=True)
    with ThreadPoolExecutor(5) as pool:list(pool.map(review,QUESTIONS))
