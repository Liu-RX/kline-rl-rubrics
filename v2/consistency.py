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
        if row['ref'] in ('V2','V3') and row['score']==0:
            actions=[evidence[n]['call'] for n in row['evidence']]
            points=[a for a in actions if a['tool'] in {'hover','zoom','drag','click_xy'}]
            if any(not 0<=a.get('y',0)<900 or not 0<=a.get('y2',0)<900 for a in points):
                row.update(original_score=0,original_reason=row['why'],score=None,
                           why='交互坐标超出视口，必须居中后重新取证')
            elif (len(points)==1 and re.search('未发生|未触发|无反应|未改变|未更新|未响应',row['why'])
                  and not any(a['tool'] in ('click_ref','click') for a in actions)):
                row.update(original_score=0,original_reason=row['why'],score=None,
                           why='仅一次坐标操作未见响应，需排除未命中或控件未激活')
        if row['score']!=1:
            continue
        if row['ref']=='M1' and re.search('首末|首日收盘|第1日收盘|首个交易日收盘',row['statement']):
            field='return_pct'
        elif row['ref']=='M2' and '回撤' in row['statement'] and '收盘' in row['statement']:
            field='drawdown_pct'
        else:
            continue
        refs=[evidence[n] for n in row['evidence']]
        math=[r['result'] for r in refs if r['call']['tool']=='math' and field in r['result']]
        if not math:
            row.update(original_score=1,original_reason=row['why'],score=None,why='缺少对应复算指标')
            continue
        observed=[]
        for ref in refs:
            tool=ref['call']['tool']
            if tool=='answer' and answer:
                observed.append(answer)
            elif tool!='math' and not ref['call'].get('path','').endswith(('.csv','.json')):
                observed.extend(str(ref['result'].get(k,'')) for k in ['after','text','snapshot'])
        if any(contains_pct(s,D(m[field])*sign) for m in math for s in observed
               for sign in ((1,-1) if field=='drawdown_pct' else (1,))):
            continue
        row['original_score']=row['score']
        row['original_reason']=row['why']
        row['score']=None
        row['why']='引用的交付文本未匹配对应复算值，需核对基准、精度或仅截图显示的数值。'
