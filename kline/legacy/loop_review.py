"""Review first-pass results against independent observations; preserve both passes."""
from kline.legacy.loop_judge import *

REVIEW="""你正在复核自己先前的K线可读性评分。输入含独立评审意见和初判，它们都可能有错，以实际截图为准。返回JSON {"rows":{"1":[0或0.5或1,"明确位置与证据"],"2":[...],"3":[...],"4":[...]},"feedback":"概括采用或驳回的意见"}。必须4条。默认图、滚到图表中央、滚轮缩放及局部特写均是同一页面。仅评可读性。严禁因为首屏未展示完整内容、没有内嵌表格、字段缺失、数字计算、交互功能、题面未要求的设计偏好扣视觉分。页面可向下滚动。不要杜撰具体交易日期。
1 常驻标注与蜡烛相遮，含底色或文字覆盖实体、影线。多根被明显切断判0，局部遮挡一两根判0.5。文字与蜡烛交叉影响识读算遮挡。几何候选仅供参考。不可把正常连线、圆点接触当成遮挡。
2 标注文字或数值实际被边界切掉、重叠影响识读。不能把截图视口截断当作边界裁切。
3 日期、量轴或价格轴与其他元素重叠，实际读不清。短日期轴确被滑块覆盖应扣；能滚动看到的轴不扣。
4 统计区和说明布局可读性。只看重叠、文字溢出、明显难读，不因文件或功能缺失扣分。轻微贴边、常规滚动或留白均不扣分。
同一问题仅归一个条目。无明显问题必须1。局部影响0.5，严重影响0。理由不超过65字。"""
SECOND="""请基于完整证据复判可疑客观项。交付已确认存在且可打开，文件工具某个关键词查不到不等于文件缺失。初次悬停实测完整文本优先于截断样本，禁止猜测。交付说明中的金融解释不能把从峰值回撤混同于相对买入本金的浮亏；比对具体原句上下文。首屏之外内容允许滚动。没有明确反证不推翻有证据的通过。涨跌幅重复偏差且最大偏差超过0.01个百分点时该浮窗项记0，不能因截断误称缺字段。只返回JSON {"rows":{"编号":[0或1,"具体证据"]}}。只评required。"""

def review(job):
    q,r,mode=job
    t=r['run_id'];f=t+'.json'
    if not (LOOP/mode/f).exists():raise FileNotFoundError(t)
    original=read(LOOP/mode/f)['rows']
    dest=LOOP/('review_'+mode)/f
    if mode=='visual' and dest.exists():return
    independent=next(read(p)[t] for p in (LOOP/'blind').glob('*.json') if t in read(p))
    rules=read(LOOP/'rules'/(q['id']+'.json'))
    images=[]
    if mode=='visual':
        folder=LOOP/'shots'/t
        paths=['default.png','center.png','centerzoom.png']+[p.name for p in sorted(folder.glob('*[0-9].png'))]
        images=[(p,(folder/p).read_bytes()) for p in paths]
        payload=dict(first=original,independent=independent,criteria=rules['subjective'],probes=read(LOOP/'probes'/f))
        prompt=REVIEW
    else:
        prior=read(OUT/'published'/f)
        claims=read(OUT/'claims'/f)
        want={i:rules['objective'][int(i)-1] for i,v in original.items() if not v[0] or i in prior['facts'] or i in claims['required'] or (int(i)<=len(prior['rows'])-2 and not prior['rows'][int(i)-1][0])}
        want.update({str(i):x for i,x in enumerate(rules['objective'],1) if '矛盾' in x})
        if dest.exists() and want.keys()<=read(dest)['rows'].keys():return
        if not want:return
        prompt=SECOND
        ws=Workspace(DATA/'tasks'/t/'workspace')
        payload=dict(query=q['query'],required=want,independent=independent,contradictions=prior['facts'],metrics=claims,
                     delivery=r['files'],first=read(OUT/'raw'/f)['states']['initial'],
                     proof=read(BASE/'proof'/f),report=ws.tool(dict(path='final_answer.md',length=3200)),
                     context=ws.tool(dict(path=r['pages'][0],find='浮亏')))
    for attempt in range(6):
        if mode=='objective' and attempt>=2:
            payload={k:v for k,v in payload.items() if k in ('required','contradictions','metrics','first','delivery','retry')}
            prompt=SECOND+' contradictions已交叉验证，等于阈值不满足超过，逐条引用矛盾判0。'
        try:
            result=ask(prompt,payload,images)
            if mode=='objective':
                result['rows']=accept(result['rows'],want,prior['facts'])
            else:
                assert all(result['rows'][str(i)][0] in (0,.5,1) for i in range(1,5))
            save(dest,result)
            print(t,mode,[i for i,x in result['rows'].items() if x[0]<1],flush=True)
            return
        except Exception as e:
            payload['retry']=str(e)[:60]
    raise RuntimeError(t)

if __name__=='__main__':
    atomic.client=Services.load(ROOT.parent/'1214_model_api_config')
    with ThreadPoolExecutor(10) as pool:list(pool.map(review,[(q,r,m) for q in held() for r in q['runs'] for m in ('visual','objective')]))
