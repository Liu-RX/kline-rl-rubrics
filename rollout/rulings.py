"""Objective evidence and exact comparisons; preserve absent evidence as no override."""
import re
from decimal import Decimal as D
from .anchor_audit import factor_at
from .challenge import BASE
from .experiment import load,DATA
from .financial import calculate
from v2.workspace import Workspace
from v2.ledger import comparison

FIELDS={'delta':'首日偏差','bias_pct':'乖离率','first_ma20':'首日完整','ma20':'末日MA20','truncated':'首日截断'}

def assess(field,term,page,reading,expected):
    compact=re.sub(r'（[^）]*）|\s','',term)
    if field not in FIELDS or FIELDS[field] not in compact:return
    reading=reading.removesuffix('元')
    if not re.fullmatch(r'[+−-]?\d+(?:\.\d{1,10})?%?',reading):return
    if not re.search(r'(?<![\d.])'+re.escape(reading)+r'(?![\d.])',page):return
    if expected is None:return
    return comparison(field,D(expected),reading)

def transitions(rows):
    data=sorted((r['date'],D(r['factor'])) for r in rows if 'factor' in r)
    return [d for (_,a),(d,b) in zip(data,data[1:]) if a!=b]

def judge(case,spec,review):
    root=case/'submission'
    page=load(BASE/case.name/'initial.json')['page']
    text=page+'\n'+(root/'final_answer.md').read_text()
    terms={i['id']:i['statement'] for i in spec['items'] if not i['visual']}
    markets=load(root/'market.json') if (root/'market.json').exists() else []
    markets=[m for m in markets if m['symbol'].split('.')[0] in spec['query']]
    ref=calculate(case,spec['query'])
    if ref.get('warning') and len(markets)==1:
        ws=Workspace(DATA/'tasks'/case.name/'workspace')
        factor=factor_at(ws,markets[0]['symbol'],ref['anchor'])
        if factor:
            extra=dict(symbol=markets[0]['symbol'],rows=[dict(date=ref['anchor'],factor=factor)])
            ref=calculate(case,spec['query'],extra=[extra])
    verdict={}
    def put(i,score,why):
        verdict[i]=dict(id=i,score=score,why=why,source='ledger')
    for c in review['claims']:
        field=c['field']
        expected=ref.get(field,ref.get('adjusted',{}).get(field))
        i=c['id']
        correct=assess(field,terms[i],page,c['reading'],expected)
        if correct is not None:put(i,correct,f"{field} 全精度 {expected}，页面 {c['reading']}，按显示位数末步舍入")
    for i,t in terms.items():
        if '成交量单位为股' in t and '明细' in t:
            for line in page.splitlines():
                if '\t' in line and re.search(r'成交量[（(]手[）)]',line) and not re.search(r'成交量[（(]股',line):
                    put(i,0,'明细表头要求股，实际为 '+line[:110])
        if '复权计算说明' in t and len(markets)==1:
            rows=markets[0]['rows']
            changes=transitions(rows)
            dates={r['date'] for r in rows if 'factor' in r}
            for day in re.findall(r'(20\d\d-\d\d-\d\d)\s*(?:为除权除息日|除权除息|起因子由|由\s*\d+\.\d+\s*变为)',text):
                if dates and day in dates and day>min(dates) and day not in changes:
                    put(i,0,f'披露因子变化日 {day} 未发生跳变，同份底稿变更日 {changes}')
        if '前复权' in t and '基准' in t and '说明' not in t and re.search('图表采用|当日因子除以|以.*为基准日',t):
            for report in ref.get('csv',[]):
                # A material scale discrepancy across an entire OHLC row. Never
                # penalize a last-digit double rounding or a missing observation.
                for row in report.get('scale_errors',[]):
                    put(i,0,f"{report['file']} {row['date']} 四价同比例偏离，收盘 {row['actual']}，标准前复权 {row['expected']}")
                    break
    return verdict
