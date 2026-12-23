"""Evidence precedence: bound arithmetic, observed sample, then separately investigated opinions."""
import re
from .trial import BASE,DATA,load,save,digest
from .judge import aggregate
from .panel_checks import check_panel,DATE,adjustment
from .ledger import comparison,D


def timeline(c,ledger):
    changes=ledger.get('source',{}).get('factor_changes',[])
    if not changes:return
    home=DATA/'tasks'/c['id']/'workspace'
    for p in [home/'final_answer.md',*(home/n for n in c['pages'])]:
        text=p.read_text().replace('*','')
        for m in re.finditer(r'(?:因子在\s*)?('+DATE+r')\s*(?:起因子由|由 [\d.]+ 变为|起为原始价)',text):
            d=m[1]
            if d not in changes and ledger['source']['first']<=d<=ledger['source']['last']:
                return f"{p.name} 声明 {d} 起切换，行情表实际因子变更日 {'、'.join(changes)}"


def decide(c,stage='challenge'):
    key=c['id']
    spec=load(BASE/'release'/(c['query_id']+'.json'))
    version=spec.pop('version')
    assert digest(spec)==version
    groups=[]
    for name in dict.fromkeys(['initial',stage]):
        a=load(BASE/name/key/'decision.json')
        assert a['version']==version
        groups.append({r['id']:r for r in a['rows']})
    ledger=load(BASE/'initial'/key/'ledger.json')
    panel=check_panel(c)
    tests=ledger.get('tests',{})
    checks=panel.get('checks',{})
    audit=adjustment(c,spec['market'],ledger) if stage=='challenge' else {}
    tables=load(BASE/'tables'/key/'facts.json') if stage=='challenge' else []
    rows=[]
    for item in spec['items']:
        ref=item['ref']
        text=item['statement']
        name=item.get('metric')
        def emit(score,why,origin):
            rows.append(dict(item,score=score,why=why,origin=origin))
        if stage=='challenge' and ref=='F6' and re.search('成交量单位[为是： ]*股',spec['query']):
            for t in tables:
                headers=[v for v in t['header'] if '成交量' in v]
                if headers and all('手' in v and '股' not in v for v in headers):
                    emit(0,f"明细 {t['count']} 行，量列表头为{'、'.join(headers)}，题面要求股。此项不判断浮窗手数",'单位对账')
                    break
            if len(rows) and rows[-1]['id']==item['id']:continue
        if ref=='M3' and tables and tables[0].get('errors'):
            bad=tables[0]['errors']
            e=bad[0]
            emit(0,f"{tables[0]['verified']} 个可解析收益中 {len(bad)} 个不符。例如 {e['day']} 显示 {e['display']}，按 {e['close']} / {e['previous']} − 1 得 {float(e['expected']):.5f}%",'逐日对账')
            continue
        if name=='close0' and stage=='challenge':
            if audit.get('errors'):
                e=audit['errors'][0]
                emit(0,f"抽查及逐日核对 {audit['checked']} 行，{len(audit['errors'])} 行不符。{e['date']} 显示 {e['observed']}，复算 {float(e['expected']):.6f}",'复权对账')
            elif audit.get('first'):
                e=audit['first']
                emit(e['score'],f"首日明细 {e['actual']}，复算 {float(e['expected']):.6f}",'复权对账')
            elif audit.get('checked') and audit['checked']==ledger['source']['count']:
                emit(1,f"{audit['checked']} 行前复权收盘按明细精度逐日匹配",'复权对账')
            else:emit(None,'缺同标的行情、基准日因子或独立明细读数','数值待核')
            continue
        if name:
            test=tests.get(name,{})
            if name in audit.get('local',{}) and audit.get('errors') and test.get('score')==0:
                local=D(audit['local'][name])
                if comparison(name,local,test['reading'])==1:
                    emit(1,f"显示 {test['reading']}，按交付收盘复算 {float(local):.6f}%，公式一致。复权错误单计",'根因归属')
                    continue
            if test.get('score') is None:
                emit(None,ledger.get('error','缺失可验证的原文数值或复算输入'),'数值待核')
            else:
                reason=f"显示 {test['reading']}，复算 {float(test['expected']):.8f}"+('%' if name.endswith('_pct') else '')
                if name in ('return_pct','drawdown_pct') and tests.get('close0',{}).get('score')==0 and not test['score']:
                    emit(None,reason+'。先核对前复权错误，不重复扣分','关联待核')
                else:
                    emit(test['score'],reason,'精度比较')
            continue
        if ref=='B2':
            error=timeline(c,ledger)
            if error:
                emit(0,error,'声明对账')
                continue
        if ref=='F1' and panel and '同日' not in text and '内部自洽' in text:
            emit(int(not panel['invalid_ohlcv']),f"逐行检查 {panel['n']} 行日期、四价关系及非负量，异常 {len(panel['invalid_ohlcv'])} 行",'明细检查')
            continue
        required=[]
        if '框选' in text and item['kind']=='math':
            for pat,k in [('总成交|合计','volume'),('最大.*量|成交量最大','peak'),('最高价','high'),('最低价','low')]:
                if re.search(pat,text):required.append(k)
        if ('周线' in text or '逐周' in text) and item['kind']=='math':
            if '最高价' in text:required=['high','low']
            elif '成交量' in text:required=['week_volume']
            elif '开盘' in text:required=['open','close']
        if '周线' in text and '悬停' in text and checks.get('week_range',{}).get('score')==0:
            required=['week_range']
        if required and all(k in checks and checks[k]['score'] is not None for k in required):
            pairs=[checks[k] for k in required]
            emit(min(v['score'] for v in pairs),' 至 '.join(panel['sample'])+' · '+ '，'.join(
                f"显示 {v['observed']}，明细复算 {v['expected']}{v.get('unit','')}" for v in pairs),'交互抽查')
            continue
        initial=groups[0][item['id']]
        second=groups[-1][item['id']]
        a,b=initial['score'],second['score']
        if a!=b and None not in (a,b):
            emit(None,'两次调查意见冲突，需复核原始证据','冲突待核')
            continue
        selected=second if b is not None else initial
        score,why=selected['score'],selected['why']
        if ref=='V5' and '回撤' in text and score==0 and tests.get('drawdown_pct',{}).get('score')==0:
            emit(None,'数值偏差已由复算检查处理，单独核对展示位置','关联待核')
        elif score==0 and re.search('未实测|未实际|没测试|未核实',why):
            emit(None,why,'取证不足')
        elif score==0 and ref=='B2' and '除息日' in why and not timeline(c,ledger):
            emit(None,'除息日和因子生效日未必相同，需进一步核实','口径待核')
        else:
            emit(score,why,'一致' if len(groups)>1 and a==b else ('复核补证' if b is not None and len(groups)>1 else '初评'))
    return dict(aggregate(rows),version=version,panel=panel,adjustment=audit)


if __name__=='__main__':
    for c in load(BASE/'cases.json'):
        for stage,out in [('initial','round1'),('challenge','final')]:
            if (BASE/stage/c['id']/'decision.json').exists():
                report=decide(c,stage)
                save(BASE/out/(c['id']+'.json'),report)
