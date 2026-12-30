"""Adjudicate measurement vs screenshot and prevent objective/visual duplicate loss."""
from kline.legacy.loop_review import *

def resolve(job):
    q,r=job
    f=r['run_id']+'.json'
    edges=read(LOOP/'edges'/f)
    v=read(LOOP/'review_visual'/f)['rows']
    claims=read(OUT/'claims'/f)
    labels=read(OUT/'evidence'/f)['labels']
    check_half=[s for s in claims['lines'] if '一半' in s and '水下' in s]
    if not (edges or labels or check_half):return
    dest=LOOP/'resolved'/f
    if dest.exists():return
    required={}
    if edges:
        for x in edges:
            k='2' if any(c in x['text'] for c in '最高低收') else '3'
            required[k]=v[k]
    if labels:required['4']=v['4']
    if check_half:required['claim']=claims['lines']
    data=dict(required=required,canvas_bounds=edges,already_penalized_labels=labels)
    folder=LOOP/'shots'/r['run_id']
    prompt="""复核只返回JSON {"rows":{"required编号":[分数,"具体证据"]}}。仅评列出的键。画布中标签的真实文字、边界框与画布宽高由绘制工具提供。对比图像核验。第2项只看标注互遮或文字裁切；第3项只看轴可读性。保留上一轮有证据的其它问题。裁掉整个字或日期数字导致局部缺损0.5，肉眼难辨的贴边或小于3像素偏差且内容正常不扣，整片不可读0。第4项只评布局，undefined问题已在客观项扣分，不得重复。若有claim则独立核对原文内数值矛盾，实际水下超过90%与近一半互相矛盾判0，否则1。"""
    for _ in range(5):
        try:
            out=ask(prompt,data,[('center',(folder/'center.png').read_bytes()),('zoom',(folder/'centerzoom.png').read_bytes())])
            rows={k:out['rows'][k] for k in required}
            assert all(v[0] in (0,.5,1) and v[1] for v in rows.values())
            save(dest,rows)
            return
        except Exception:pass
    raise RuntimeError(f)

if __name__=='__main__':
    atomic.client=Services.load(ROOT.parent/'1214_model_api_config')
    with ThreadPoolExecutor(7) as pool:list(pool.map(resolve,[(q,r) for q in held() for r in q['runs']]))
