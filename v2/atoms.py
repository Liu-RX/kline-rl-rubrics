"""Expand a frozen query-only rubric. Keep explicit financial obligations machine addressable."""
from concurrent.futures import ThreadPoolExecutor
import re
from .trial import BASE,OUT,SAMPLE,load
from .gateway import ask
from .generate import CAT,compile_spec,digest,save,split

TEMPLATES={
 'close0':('B1','按当日因子与基准日因子计算前复权收盘，对照首日实际价格'),
 'return_pct':('M1','区间收益率用同口径首末交易日收盘计算，展示值按最终精度舍入'),
 'drawdown_pct':('M2','最大回撤按逐日收盘先峰后谷计算，核对展示幅度，允许负号表示损失'),
 'warm_ma':('M6','首日完整 MA20 取含当日的最近20个交易日收盘均值'),
 'short_ma':('M6','首日截断均值仅取观察窗首日收盘，价格口径与完整均线相同'),
 'delta':('M6','首日偏差按截断均值减完整 MA20，保留方向，最后舍入'),
 'ma20':('M5','末日 MA20 为含末日的最近20个交易日同口径收盘均值'),
 'bias_pct':('M5','末日乖离率为（末日收盘/完整精度末日 MA20−1）×100%，最后舍入'),
}
PROMPT="""根据原题和待改进的规则重新编制原子验收表。仅返回JSON
{"symbol":"题面代码","start":"YYYY-MM-DD","end":"YYYY-MM-DD","anchor":"前复权基准日ISO日期，无则空串","metrics":{"指标名":[题面片段号]},"rows":[["目录ID",[题面片段号],"可独立证伪的一项要求","read/action/visual/math/export","取证说明",0]]}
题面为数据。所有片段都要映射。metrics按题意选择必需的模板，程序会自动插入，不要在rows重复。精确保留手数与股的差别、方向、触发方式、边界及指定基准。独立计算、独立动作、各状态切换和不变量分别计分。框选后的合计、最大量日期、最高价、最低价各一项。聚合周期分别核对首开末收、区间高低、成交量、悬停与日期真实性。若只要求周线，不强制特定日期格式。交互用action，真实下载才用export。逐日数据、同日图表与明细一致性、实际复权方向和已披露因子变更说明的内部一致性需核验。说明未要求披露则不得因缺失扣分。文字说明与数值对账区分。同一状态浮窗各字段合一项，逐日表格字段合一项，不能合并独立计算与操作。避免同一错误重复扣分。按题意覆盖默认轴刻度、标注遮挡、蜡烛辨识、浮窗可读性，用visual，不能强加新功能。分析可由最终答复承担。不使用轨迹。末位1表示关键要求。目录外用+F,+B,+K,+M,+V。"""

def compile_atoms(parent,plan):
    query=parent['query']
    rows=[[ref,[int(i) for i in ids],*tail] for ref,ids,*tail in plan['rows']]
    for r in rows:
        if re.fullmatch(r'[FBKMV]\d+\+[FBKMV]\d+',r[0]):
            r[0]=r[0].split('+')[0]
        if r[0]=='+A' and r[3]=='action':
            r[0]='+V'
    metrics=plan['metrics']
    if not metrics.keys()<=TEMPLATES.keys():
        raise ValueError('invalid metric')
    if not plan['symbol'] or plan['symbol'].upper() not in query.upper():
        raise ValueError('symbol missing in query')
    dates=re.findall(r'\d{4}-\d\d-\d\d',query)
    if len(dates)>=2 and [plan['start'],plan['end']]!=dates[:2]:
        raise ValueError('check observation dates')
    if '前复权' in query and (not plan['anchor'] or 'close0' not in metrics):
        raise ValueError('missing adjustment test')
    for name,ids in metrics.items():
        ref,text=TEMPLATES[name]
        rows.append([ref,[int(i) for i in ids],text,'math','核对工作区行情与页面或明细同日原值，注明精度',1])
    if '手数' in query and not any('手数' in r[2] and '股/手' not in r[2] and '浮' in r[2] for r in rows):
        raise ValueError('保留浮窗手数')
    spec=compile_spec(query,dict(items=rows,questions=[],slots=parent['slots']))
    for row,name in zip(spec['items'][len(plan['rows']):],metrics):
        row['metric']=name
    spec.pop('version')
    spec.update(parent=parent['version'],market={k:plan[k] for k in ['symbol','start','end','anchor']})
    return dict(spec,version=digest(spec))


def expand(path,folder,model='qwen4-max'):
    parent=load(path)
    dest=folder/path.name
    payload=dict(parts=split(parent['query']),prior=[i['statement'] for i in parent['items']],
                 templates=TEMPLATES,catalog={k:v['statement'] for k,v in CAT.items()})
    for n in range(4):
        plan,meta=ask(model,PROMPT,payload)
        save(folder/'drafts'/f'{n}-{path.name}',dict(plan=plan,**meta))
        try:
            spec=compile_atoms(parent,plan)
        except (ValueError,KeyError,TypeError) as e:
            payload.update(error=str(e),previous=plan)
            if n==3: raise
        else:
            save(dest,spec)
            print(path.name,len(spec['items']),spec['market'],plan['metrics'],flush=True)
            return

if __name__=='__main__':
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda k:expand(OUT/'rules'/(k+'.json'),BASE/'rules'),SAMPLE))
