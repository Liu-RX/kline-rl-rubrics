"""Conservative post-check. Revoke unsupported passes without inventing failures."""
import re
from decimal import Decimal as D,ROUND_HALF_UP,InvalidOperation


def contains_pct(text,expected):
    text=text.replace('−','-').replace('％','%')
    for token in re.findall(r'[-+]?\d+(?:\.\d+)?(?=\s*%)',text):
        try:
            val=D(token)
            if expected.quantize(D(1).scaleb(val.as_tuple().exponent),rounding=ROUND_HALF_UP)==val:
                return True
        except InvalidOperation:
            continue
    return False


def check(rows,log,answer):
    """Only enforce the explicit closing-price endpoint rule on cited text evidence."""
    evidence={e['id']:e for e in log if 'result' in e}
    for row in rows:
        if row['ref']!='M1' or row['score']!=1 or not re.search('首末|首日收盘|第1日收盘|首个交易日收盘',row['statement']):
            continue
        refs=[evidence[n] for n in row['evidence']]
        math=[r['result'] for r in refs if r['call']['tool']=='math' and 'return_pct' in r['result']]
        if not math:
            continue
        observed=[]
        for ref in refs:
            tool=ref['call']['tool']
            if tool=='answer' and answer:
                observed.append(answer)
            elif tool!='math' and tool!='trace':
                observed.extend(str(ref['result'].get(k,'')) for k in ['after','text','snapshot'])
        if any(contains_pct(s,D(m['return_pct'])) for m in math for s in observed):
            continue
        row['original_score']=row['score']
        row['original_reason']=row['why']
        row['score']=None
        row['why']='引用的交付文本未匹配首末收盘复算值，需核对基准、精度或仅截图显示的数值。'
