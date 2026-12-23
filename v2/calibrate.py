"""Replay evidence-sensitive votes, then isolate the narrow viewport addition."""
from concurrent.futures import ThreadPoolExecutor
from .verdict import BASE,load,save,digest,votes,aggregate

GUIDE="""
专项按操作顺序查看。滚轮看zoom对比前一张center_chart，不能以drag或reset替代。仅一端未测不可推定失败。主副图日期区间变化是缩放的直接证据。
指定并排必须在默认桌面截图左右同一行，明确查对两张卡片的上下位置，纵向堆叠不算。浮窗自身无法读才判0，局部临时挡住常驻极值、浮窗仍可读判0.5，无实际遮挡判1。缩放悬停也要检查。
窄屏只看标注为窄屏的截图，比较价格轴、标签、统计框与蜡烛相对位置，正常可滚动或页面整体等比缩小不扣，局部实际遮挡0.5，大范围不可读0。"""

def narrow(spec):
    item=dict(id='viewport480',ref='窄屏',dimension='viz',kind='visual',gate=False,
              statement='窄屏下主图的可读性，检查文字、标注和蜡烛能否辨认。',
              observable='480px 居中主图，按可见遮挡和裁切程度判定',source_quote=['通用交付质检 · V1 窄屏项'])
    result=dict(spec,items=spec['items']+[item])
    result['compiled_from']=result.pop('version')
    return dict(result,version=digest(result))


def run(c):
    k=c['id']+'.json'
    q=c['query_id']+'.json'
    spec=load(BASE/'rubrics'/q)
    report=load(BASE/'forced'/k)
    assert spec['version']==report['version']
    updated=narrow(spec)
    selected=[r for r in report['rows'] if r['ref']=='V8' or '并排' in r['statement'] or
              ('previous' in r and (r.get('metric') or r['kind']=='action' or r['ref']=='V10'))]
    extra=updated['items'][-1].copy()
    rules=selected+[extra]
    result=votes(c,spec,report,[(r['statement'],r['kind']=='visual' or '并排' in r['statement']) for r in rules],GUIDE)
    for j,r in enumerate(rules):
        v=result[j]
        if r['kind']!='visual' and v['score']==.5:raise ValueError('objective must be binary')
        if r.get('metric') and r['metric'] not in ('drawdown_pct','return_pct','bias_pct'):
            v.update(confidence='低')
        r.update(v,origin='专项终审 · '+v['confidence']+'信心 · '+v['evidence_key'])
    report.update(aggregate(report['rows']))
    save(BASE/'calibrated'/k,report)
    report.update(aggregate(report['rows']+[extra]),version=updated['version'])
    save(BASE/'extended'/k,report)
    return updated


if __name__=='__main__':
    cases=load(BASE/'cases.json')
    with ThreadPoolExecutor(5) as pool:
        for c,spec in zip(cases,pool.map(run,cases)):
            save(BASE/'extended/rules'/(c['query_id']+'.json'),spec)
            print(c['id'],flush=True)
