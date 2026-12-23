"""Publish the reviewed scope as a separate version. Keep original model judgments."""
from .trial import BASE,load,save,digest
from .settle import decide
from .judge import aggregate


def revised(spec):
    rows=[]
    for source in spec['items']:
        r=source.copy()
        if r.get('metric')=='close0':
            r.update(statement='核对同日收盘的前复权方向及基准。具备逐日 CSV 时逐日核对，否则抽查首日明细。',observable='收盘 × 当日因子 ÷ 基准日因子，与交付收盘列按显示精度比较')
        if r.get('metric') in ('return_pct','drawdown_pct'):
            r['observable']='对照基准序列；若上游复权已判错，按交付收盘重算，单独评价公式。'
        if r['ref']=='V11' and '表头不滚走' in r['statement'] and '固定表头' not in spec['query']:
            r.update(statement=r['statement'].replace('且表头不滚走',''),observable='检查表格首末截图与题面样式，不强制固定表头')
        if r['ref']=='V5' and '回撤' in r['statement']:
            r.update(statement='界面按题意标出回撤幅度，读数清楚可辨。',observable='查看图表及统计区域，计算值单独核验')
        rows.append(r)
    result=dict(spec,items=rows)
    result['compiled_from']=result.pop('version')
    return dict(result,version=digest(result))


def run(c):
    key=c['id']
    name=c['query_id']+'.json'
    release=revised(load(BASE/'release'/name))
    save(BASE/'rubrics'/name,release)
    report=decide(c)
    visual=load(BASE/'visual'/(key+'.json'))['rows']
    for rule,r in zip(release['items'],report['rows']):
        assert r['id']==rule['id']
        r.update(rule)
        if r['id'] in visual:
            score,why,image=visual[r['id']]
            if image in [1,2] and score in ([0,.5,1] if r['kind']=='visual' else [0,1]):
                r.update(score=score,why=why,origin='桌面专项',shot=image)
        if r['ref']=='V11' and r['kind']=='visual':
            style=load(BASE/'style'/key/'result.json')['result']
            if style['score'] in [0,.5,1]:r.update(score=style['score'],why=style['why'],origin='表格专项')
    report.update(aggregate(report['rows']),version=release['version'])
    save(BASE/'final'/(key+'.json'),report)


if __name__=='__main__':
    for c in load(BASE/'cases.json'):run(c)
