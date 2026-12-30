"""Compile applicable product QC and replay browser / frozen-market checks."""
import re
from kline.scoring.atomic import ROOT, read, save, queries
from kline.legacy.screen_local import BASE, DATA
from kline.legacy.judge_kline_rollouts import compact, verified_findings, shared_gap_reference
from kline.generation.kline_qc_coverage import applicable_checks
from kline.scoring.kline_qc_evidence import document_adjustment_mismatches

AUDIT = ROOT/"evaluation/qc_audit"
EVIDENCE = AUDIT/"evidence"
PREVIOUS = ROOT/"evaluation/three_level/results"

# Map concrete tool findings to a scoring owner, never to a product identifier.
OWNERS = {
    "published_trading_day_count": "观察窗逐日序列",
    "adjustment_boundary": "图表采用前复权|图表价格口径|前复权以",
    "adjustment_inverse": "图表采用前复权|图表价格口径|前复权以",
    "factor_claim": "因子变更日期",
    "adjustment_ratio_claim": "因子变更日期",
    "displayed_volume_unit": "成交量单位为股|成交量单位标注",
    "table_unit": "成交量单位为股|成交量单位标注",
    "hover_shares_without_hands": "悬停同一根",
    "ma_precision": "指标卡.*偏差",
    "ma_end_precision": "指标卡.*乖离率",
    "gap_rank_omission": "跳空.*第一大",
    "short_marker_context": "点击任一跳空",
    "wheel_clears_chart": "滚轮|缩放操作",
    "pan_clears_chart": "滚轮|支持缩放",
    "pan_slider_label_stale": "范围指示",
    "malformed_export": "提供逐日明细导出",
    "extreme_date": "清洗剔除前后的区间最高",
}
EXCEPTIONS = {"market_provenance"}
SPECIAL = {
    "cleaning_lineage":"核对清洗去向|最终数据|原始数据",
    "adjustment_inputs":"复权|原始价|有效昨收|股息|价格回报率",
    "cross_delivery_adjustment":"因子变更日期|含股息调整|行情字段",
    "usable_delivery": "呈现日|蜡烛图|渲染日|主图表|交付HTML",
    "extreme_markers":"标明|标记|标注|气泡",
    "volume_sync":"横向对齐|成交量副图|成交量柱|量柱",
    "candle_color":"阳线|蜡烛图在收盘|蜡烛按开收",
    "axis_overlays":"常驻文字|文字在默认|窄屏|操作后浮窗",
}


def generate(q):
    original = read(BASE/"published"/(q["id"]+".json"))["rules"]
    rules = {name:list(items) for name,items in original.items()}
    objective = rules["objective"]
    checks = [c for c in applicable_checks(q["query"]) if c.id not in EXCEPTIONS]
    active = {c.id for c in checks}
    changes = {}
    for i,text in enumerate(objective):
        addition = ""
        if "观察窗逐日序列" in text:
            addition = "页面所报交易日数与同窗去重记录数一致，预热期另计"
        elif re.search("图表采用前复权|图表价格口径|前复权以|主图K线蜡烛图采用前复权|页面标注图表.*前复权",text):
            addition = "用当日因子除以基准日因子复算，检查因子切换日及相邻交易日"
        elif "volume_share_unit" in active and "成交量单位为股" in text:
            addition = "检查副图轴和逐日明细的实际单位，浮窗手数单独验收"
        elif "提供逐日明细导出" in text:
            addition = "实测下载各报价模式的文件，每行列数与表头匹配"
        elif re.search("滚轮|支持缩放",text):
            addition = "缩放后可见日期范围改变，继续操作已提供的平移功能至边界时主图仍有效绘制"
        elif "指标卡" in text and re.search("偏差|乖离率",text):
            addition = "按未舍入价格计算，最后一步再按页面精度舍入"
        elif "清洗剔除前后的区间最高" in text:
            addition = "如报告列明极值日期，应与实际最高最低记录对应"
        elif "象限的天数统计项" in text or "可观察价涨量增日计数" in text or "次日上涨率以" in text:
            addition = "逐日复算，首日比较值取窗外上一交易日，相等归入不涨或不增"
        elif re.search("调仓前股票权重|目标股票市值按|理论调仓股数|调仓股数按100|期末总资产按|调仓后股票权重",text):
            addition = "按末日不复权收盘逐步复算后核对显示结果"
        elif "点击任一跳空" in text:
            addition = "逐个点击全部标记，分别核对前后窗口长度"
        if addition:
            objective[i] = text+"。"+addition
            changes[str(i+1)] = addition
    if "cross_delivery_adjustment" in active and "前复权" in q["query"]:
        objective.append("复权计算说明与实际因子序列一致，核对已披露的因子变更日期或比值")
    if "滑块" in q["query"]:
        objective.append("图表视窗变化后，滑块范围指示与主图可见时间窗同步")
    for i in range(len(original["objective"]),len(objective)):
        changes[str(i+1)] = "新增"
    plan = []
    for c in checks:
        pattern = SPECIAL.get(c.id,c.owner)
        targets = [i for i,t in enumerate(objective+rules["subjective"],1) if re.search(pattern,t)]
        if not targets:
            raise ValueError(f"{q['id']} lacks an owner for {c.id}")
        plan.append(dict(code=c.rule,id=c.id,method=c.method,item=c.item,anchor=c.anchors,targets=targets))
    return dict(rules=rules,changes=changes,checks=plan)


def collect(q,data,gap,spec):
    tid = data["run_id"]
    workspace = DATA/"tasks"/tid/"workspace"
    proof = compact(data,q["query"])
    refs = proof["M"]["recomputed"]
    findings,notes = verified_findings(data,workspace,q["id"],q["query"],gap)
    nav=read(AUDIT/"navigation"/tid/"probe.json")
    proof["navigation"]=nav
    if nav and nav["initial"].get("painted_samples") and nav["zoom"].get("painted_samples"):
        if nav["pan"].get("painted_samples")==0 and nav["pan"]["errors"]:
            findings.append(dict(kind="pan_clears_chart",evidence=
                f"缩放后从主图宽度82%拖到18%，画布非透明采样从{nav['zoom']['painted_samples']}降到0，报错 {nav['pan']['errors'][0]}"))
    for item in document_adjustment_mismatches(workspace,data["declared"],refs):
        findings.append(dict(kind="factor_claim",evidence=item["evidence"]))
    for h in data["html"].values():
        for export in h.get("quote_exports",[]):
            if export.get("malformed_rows"):
                findings.append(dict(kind="malformed_export",evidence=
                    f"{export['mode']}实际下载 {export['data_rows']} 行，{export['malformed_rows']} 行列数与表头不匹配"))
        if any(c["id"]=="volume_share_unit" for c in spec["checks"]):
            for table in h.get("initial",{}).get("tables",[]):
                header=" ".join(str(s) for s in table[1:3])
                units=re.findall(r"成交量\s*[(（]([万亿]?[股手])[）)]",header)
                if units and all("手" in u for u in units):
                    findings.append(dict(kind="table_unit",evidence="逐日明细表头成交量仅用"+units[0]+"，题设要求股"))
    owners = {}
    for f in findings:
        kind = f["kind"]
        if kind not in OWNERS:
            continue
        matches = [i for i,text in enumerate(spec["rules"]["objective"],1) if re.search(OWNERS[kind],text)]
        if not matches:
            raise ValueError((tid,kind))
        owners.setdefault(str(matches[0]),[]).append(f)
    proof["M"].pop("sources",None)
    proof["M"].pop("public_quote_pages",None)
    proof["notes"]=notes
    proof["findings"]=owners
    return proof


def prepare():
    for q in queries():
        spec=generate(q)
        save(AUDIT/"spec"/(q["id"]+".json"),spec)
        evidence=[read(EVIDENCE/(r["run_id"]+".json")) for r in q["runs"]]
        gap=shared_gap_reference(evidence,q["query"])
        for data in evidence:
            proof=collect(q,data,gap,spec)
            save(AUDIT/"proof"/(data["run_id"]+".json"),proof)


if __name__=="__main__":
    prepare()
