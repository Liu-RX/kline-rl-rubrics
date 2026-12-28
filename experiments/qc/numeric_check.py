"""Validate the numerical witness before an independent review of its provenance."""
from decimal import Decimal,InvalidOperation
import json

def accounts(result):
    rows=[]
    if result.get('exit')!=0:return rows
    for line in result['stdout'].splitlines():
        if not line.startswith('AUDIT '):continue
        try:
            a=json.loads(line[6:])
            if not isinstance(a,dict) or not all(isinstance(a.get(k),str) and a[k].strip()
                    for k in ('metric','date','basis','inputs','unit','shown')):continue
            v=Decimal(str(a['computed']))
            shown=Decimal(a['shown'])
            if not v.is_finite() or not shown.is_finite() or not -12<=shown.as_tuple().exponent<=0:continue
            tol=Decimal('0.5').scaleb(shown.as_tuple().exponent)
            delta=v-shown
            rows.append(dict(a,difference=str(delta),mismatch=abs(delta)>tol,id=len(rows)+1))
        except (InvalidOperation,ValueError,KeyError,TypeError,ArithmeticError):continue
    return rows

INSTRUCTIONS = """
核对显式展示的指标，优先验证题目核心数值。逐日核对序列，至少检查中间日和末日。切勿据突变找错日期。每笔可核对的计算用 print('AUDIT '+json.dumps(dict(metric='指标',date='日期或区间',basis='公式、复权及基准',inputs='实际取值或数据字段及窗口位置、条数',unit='单位',shown='保持展示小数位的纯数字字符串',computed=实际复算数字))) 独占一行。全部字段用真实数据，展示值需从源码读取，百分数同单位。最多打印6笔，优先不符项。没有可核对值时打印原因或绘制验证结果。禁止把假设当作展示值。"""
