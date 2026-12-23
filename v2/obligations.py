"""Enforce cross-query coverage constraints after LLM editing."""
import re
from .trial import BASE,load,save,digest


def enforce(spec):
    query=spec['query']
    rows=[]
    for item in spec['items']:
        r=item.copy()
        ref=r['ref']
        if ref=='V10' and not re.search('自适应|纵轴|Y轴',query):continue
        if ref in ('B2','K8','B3') and re.search('因子|乖离|精度',r['statement']):continue
        if ref=='F2':
            if not re.search('注明|披露|说明',query):continue
            r.update(statement='按题面注明数据来源、取数时间和价格口径，不核查取数过程',observable='查看交付可见声明')
        if ref=='B1' and not r.get('metric'):
            r.update(statement='交付中对复权口径和基准日的声明与题面一致，各处不矛盾；未要求披露时不强求声明',observable='对照交付声明与题面，不在此重复判首日复权值')
        if ref in ('V1','V4','V5') or (ref=='+V' and re.search('最高价|最低价',r['statement'])):
            r['kind']='action'
        if ref=='V8':r['kind']='visual'
        if ref=='V10':r['kind']='action'
        if ref=='F6' and '手数' in query:
            r['statement']='核对副图与明细的成交量单位和数值，按题面使用股；浮窗手数独立检查'
        if ref=='V2' and '手数' in query:
            r['statement']='悬停浮窗显示四价、昨收、涨跌幅、手数与均线，按同日成交股数除以100核对手数及舍入'
        if '周线' in r['statement'] and '悬停' in r['statement'] and r['kind']=='action':
            r.update(statement='周线悬停显示可识别的周期日期和聚合 OHLCV。允许代表日，如声明起止范围须准确',observable='切换后悬停，对照同周交易日期和聚合读数')
        rows.append(r)
    def add(ref,trigger,kind,term,obs):
        quotes=[x for x in spec['items'] if re.search(trigger,''.join(x['source_quote']))]
        if quotes:
            rows.append(dict(ref=ref,source_quote=[next(x for x in quotes[0]['source_quote'] if re.search(trigger,x))],
                         statement=term,kind=kind,observable=obs,gate=False,
                         dimension={'B':'basis','M':'math','V':'viz'}[ref[0]]))
    add('B2','前复权','read','如披露因子切换日期、比例或算法，须与实际价格序列及底稿自洽','对照原价、复权价、切换前后日期；未披露不强制要求，区分除息日与因子日')
    if '周线' in query and not any('首开' in r['statement'] or '周开盘' in r['statement'] for r in rows):
        add('M4','周线','math','逐周开盘与收盘取实际首日开盘及末日收盘','按交易周重算并对照周线')
    if '并排' in query:
        add('V12','并排','read','题面指定并排比较的两种结果可在同一视图直接比较','查看相应指标卡或表格')
    for r in rows:r['id']='R'+digest([r['ref'],r['statement']])[:10]
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('duplicate')
    body=dict(spec,items=rows)
    body.pop('version')
    return dict(body,version=digest(body))


if __name__=='__main__':
    for p in (BASE/'frozen').glob('*.json'):
        s=enforce(load(p))
        print(p.name,len(s['items']))
        save(BASE/'release'/p.name,s)
