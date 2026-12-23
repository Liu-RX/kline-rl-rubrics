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
        if row['ref']=='M1' and re.search('首末|首日收盘|第1日收盘|首.{0,16}收盘',row['statement']):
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
        if all(any(contains_pct(s,D(m[field])*sign) for s in observed
                   for sign in ((1,-1) if field=='drawdown_pct' else (1,))) for m in math):
            continue
        row['original_score']=row['score']
        row['original_reason']=row['why']
        row['score']=None
        row['why']='引用的交付文本未匹配对应复算值，需核对基准、精度或仅截图显示的数值。'


def verify_scope(rows,log,query,answer):
    """Abstain when the cited operation or return window conflicts with the claim."""
    records={e['id']:e for e in log if 'result' in e}
    windows=set(re.findall(r'(\d{4}-\d\d-\d\d)\s*(?:至|到|~|—)\s*(\d{4}-\d\d-\d\d)',query))
    blank='空白|无蜡烛|未渲染|不渲染|渲染失败|无法渲染|未绘制'
    missing_chart=any(r['ref']=='F9' and r['score']==0 and re.search(blank,r['why']) for r in rows)
    broken_action=any(r['ref']=='V3' and r['score']==0 and re.search(blank,r['why']) for r in rows)
    for row in rows:
        if row['score'] is None:
            continue
        def hold(reason):
            row.update(original_score=row['score'],original_reason=row['why'],score=None,why=reason)
        cites=[records[n] for n in row['evidence']]
        if row['score']==0:
            if ((missing_chart and row['ref'] in ('V6','V7','V8')) or
                (broken_action and row['ref']=='V10')) and re.search(blank,row['why']):
                hold('主图渲染失败已单列，依赖该画面的次级视觉要求缺证')
                continue
            if row['kind']=='action' and re.search('未实测|未实际|没有实测|未操作|未验证|未测试',row['why']):
                hold('未实测指定操作，不能据此判失败')
                continue
            if row['ref'] in ('M1','M2') and re.search('另口径|其他口径|不同口径|口径不同',row['why']):
                hold('交付明细与复算底稿存在口径分歧，不能据此判算术错误')
                continue
            if row['ref'] in ('F6','V2','B2') and re.search('百倍|100倍|未除100|少除100|未换算',row['why']):
                if not any(e['call']['tool']=='math' and e['result'].get('volume_unit') for e in cites):
                    hold('股手换算缺少同日、同字段、明确单位的复算证据')
                    continue
        if row['score'] and row['ref'] in ('V2','V3','V8'):
            actions={'hover','hover_ref','click_xy','click_ref'} if row['ref']!='V3' else {'zoom','drag','click','click_ref','click_xy'}
            probes={(e['result'].get('page'),e['call']['tool']) for e in cites if e['call']['tool'] in actions}
            if any(e['result'].get('errors') and (e['result'].get('page'),e['call']['tool']) in probes
                   for e in records.values()):
                hold('同页同类交互出现运行异常，需复核不同面板或位置是否均有效')
            continue
        if row['kind']!='math':
            continue
        text=row['statement']
        facts=[e['result'] for e in cites if e['call']['tool']=='math']
        if row['ref']=='M7' and 'VWAP' in text.upper() and not any(m.get('vwap') for m in facts):
            hold('无明确股数与实际成交额的配对复算')
            continue
        if row['ref'] in ('M1','M2') and re.search('当月|指定月份|切换到.+月',text):
            if not any(m.get('first',{}).get('date','')[:7]==m.get('last',{}).get('date','?')[:7]
                       and m.get('n',0)>1 for m in facts):
                hold('月度结论未引用对应单月复算')
            continue
        if not (re.search('标准差|波动率|日收益.*均值|日收益.*平均',text) and
                re.search('首日.{0,16}(补|另取|基准|前一)',query)):
            continue
        stats=[]
        for m in facts:
            st=m.get('with_previous')
            if not st or st['n_returns']!=m['n_prices']:
                continue
            if len(windows)==1:
                start,end=next(iter(windows))
                if not (st['prev_date']<start<=m['first']['date']<=m['last']['date']<=end):
                    continue
                if m['source']['end']>end and m['last']['date']<end:
                    # The last calendar date may be a holiday. Check the requested end, not a guess.
                    if not any(e['result'] is m and e['call'].get('end')==end for e in cites):
                        continue
            stats.append(st)
        if not stats:
            hold('首日收益需要窗前基准，未引用与观察窗一致的含首日样本')
            continue
        if '年化' in text and '异常' not in text:
            scale=re.search(r'250|252',text)
            if not scale:
                continue
            expected={st.get('annualized_pct',{}).get(scale[0]) for st in stats}
            expected.discard(None)
            observed=' '.join((answer or '') if e['call']['tool']=='answer' else
                              str(e['result'].get('after','')) for e in cites)
            if len(expected)!=1 or bool(row['score'])!=any(contains_pct(observed,D(v)) for v in expected):
                hold('年化结论与含首日样本复算或可见百分数不一致，核对精度与展示位置')
