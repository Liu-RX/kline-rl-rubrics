"""Generate office-format K-line rubrics from UTF-8 queries."""
import argparse
import hashlib
import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path


VERSION = "2.0-query-only"
DIMENSIONS = {"market": 25, "result": 33, "interaction": 19, "evidence": 13, "visual": 10}
RATINGS = {"pass": 1, "partial": 0.5, "fail": 0, "unknown": None, "blocked_by_root": None}
CAPS = {
    "no_usable_primary_chart": 0,
    "verified_fake_or_material_market_error": 35,
    "material_core_calculation_error_or_absence": 55,
    "broken_required_key_operation": 75,
}
CHART = r"[KＫ]\s*[线图]|[日周月]\s*[KＫ]|蜡烛(?:图|线|形)|candlestick|ohlc\s*chart"
DATES = r"\d{4}[-年]\s*\d{1,2}[-月]\s*\d{1,2}|\d{1,2}\s*月\s*\d{1,2}\s*日"
PRICES = r"[前后不]复权|未复权|原始(?:价|报价)|价格口径|成交(?:量单位|额的单位)|币种|美元|单位股"
SOURCE = r"数据来源|行情来源|取数(?:时间|时点)|联网|公开(?:网页|数据|行情)|不补造|缺失信息"
PLOT = r"量能副图|成交量柱|量柱|柱状图|上下双画布|上下(?:分栏|对齐)|纵轴|轴自适应|缩略条"
STYLE = r"毛玻璃|现代斑马纹|摘(?:要|要卡)|核心指标卡|红阳绿阴|绿涨红跌|相等用灰色|对齐|图面|工作台|卖方深度|排版|一眼看到"
DETAIL = r"逐日(?:明细|行情表|行情数据|开高低收|数据)|逐日.*复[核查]|每个数都要能复算|明细同步|原始文件.*隔离"
HOVER = r"悬[停浮]|浮[窗层]|鼠标停|hover|tooltip|十字(?:准星|光标|线)"
RANGE = r"缩放|放大|滚轮|拖拽|拖动|平移|滑块|范围滑|时间轴拉动"
WEEK = r"周线|周\s*[KＫ]|自然周|日周切换"
MONTH = r"按月(?:份)?切换|月份切换|当月高低点|月度视图|月线切换"
MODES = r"(?:原始报价|不复权|原始价).{0,12}(?:与|和|及|/).{0,5}前复权|两种报价|切换后报价"
REF = r"首末收盘|首末交易日收盘|终点涨跌幅|区间涨跌幅|区间收益率|最深回撤|最大回撤"
RECOVERY = r"修复率"
EXTREMES = r"最高\s*[/／与和及]?\s*最低|最高价与最低价|最低价(?:是哪天|取观察)|最高价.*最低价|高点.{0,4}低点|高低点|最高最低分别"
ROLLING = r"(?<![a-zA-Z])MA\s*\d+(?![a-zA-Z0-9])|均线|预热|乖离率"
QUARANTINE = r"隔离|异常行|清洗前|(?:完全)?重复.{0,5}去重"
FOCUS = r"点开.{0,10}前后|点击.{0,10}前后|跳空绝对幅度"
COMPARISON = r"收益分布|少数交易日贡献|放量了价格|季度之间的趋势|隔夜跳空.*作用|归一化走势|哪个月反弹|哪几个月回撤"
ACTION = r"价格回报|含股息调整|公司行动"
RISK = r"样本标准差|样本波动率|年化波动率|ddof\s*=\s*1"
OUTLIERS = r"标准差外的异常|严格超过.{0,6}倍标准差|[2二]倍标准差"
DIRECTION = r"假阳线|假阴线|真上涨"
QUADRANTS = r"四象限|价涨量增|次日上涨率"
POSITION = r"调仓|整手取整|目标股票权重"
EXTRA_CALCULATION = r"(?:用|按|计算|算出|比较).{0,25}(?:夏普|索提诺|Sortino|Sharpe|贝塔|Beta|相关系数|信息比率)|计算(?!结果|过程|中|口径|使用|值|公式)|算出"
RESIDUAL = r"必须|不得|(?:另|分别|同时|需要|要求|请|至少|至多|仅)(?:取|列|提供|给|算|用|显示|输出|保留|包含|处理|写|导出)|报告|百分点|只接受|不要(?:用|补|标|把)"


@dataclass(frozen=True)
class Rule:
    id: str
    dimension: str
    weight: int
    trigger: str
    item: str
    evidence: str
    context: str = ""


RULES = [
    Rule("market_basis", "market", 4, PRICES,
         "图、计算和明细分别采用题设指定的价格、货币与单位。复权应从可核对的公司行动或因子计算，并锚定题设基准；图表口径与算术口径有差异时分别验证。按题意核对换算和有效昨收。",
         "将指定口径绑定到原始行情字段、公司行动或因子；复算关键边界。", r"有效昨收|现金交易使用|含股息|拆股"),
    Rule("window_return", "result", 3, REF,
         "按题面给定的统计窗口和频率重算所要求的区间收益或最大回撤。首末收盘收益用首收作分母；收盘回撤用观察窗内运行峰值与其后谷值。按题面比较回报与持有风险，或在各对应视图显示。",
         "从日收盘复算首末值、最大回撤及峰谷；切换视图时验证哪些值应变。", MONTH),
    Rule("extrema", "result", 2, EXTREMES,
         "按要求用观察范围内的日最高价、日最低价及实际交易日复算极值。题面要求在 K 线上标注或列出所有同值日期时，核对指定位置和完整日期列表。",
         "抽查极值价格与所指蜡烛；遇明确的同值规则时全量核查。"),
    Rule("relative_comparison", "result", 3, COMPARISON,
         "用同一可核查的区间与口径完成题面所述对照。写明所用比较基准，给出能定位到日期或序列的数值，并由这些数值支持研究结论。",
         "独立选择可辨别的日期或序列重算；如涉及收益归因，核对聚合方式和端点。"),
    Rule("action_returns", "result", 5, ACTION,
         "按实际公司行动区分价格回报与现金股息调整回报，必要时先消除拆股影响。按题设端点、精度和差值单位给结果，逐日涨跌基准遵从题面。",
         "使用公告或可定位的公司行动记录核查事件、日期、原始端点及两种回报。", r"百分点;;一位小数;;首日日涨跌幅"),
    Rule("drawdown_recovery", "result", 5, RECOVERY,
         "逐日找先峰后谷的最大回撤，依题面选并列峰谷和输出日期。按题定公式算期末修复率，遵守允许超过 100% 和无回撤时的处理。",
         "用同口径收盘序列重算峰谷、回撤、修复率；用同值和无回撤的序列验边界。", r"峰值日|谷底日;;并列最大回撤|无回撤"),
    Rule("rolling_window", "result", 3, ROLLING,
         "按题目指定的均线周期和价格口径选取实际交易日预热，完整窗口含当日，并与观察窗数据分开。题设要求首日完整和截断对照、带方向偏差或末日乖离时，按所给分母和方向用全精度计算后展示。",
         "用源收盘价复算首日、末日及一处内部窗口。核对最低预热数与截止日。", r"至少\d+个交易日|完整\d+日|错误截断;;偏差保留方向|首日.*同口径;;以MA\s*\d+为分母|乖离率"),
    Rule("unit_ratio", "result", 5, r"VWAP|总成交额除以总成交",
         "使用同一统计范围的实际成交额和成交股数统一单位计算 VWAP；按题设比较末日收盘，给出差值方向与相对偏离。",
         "从日成交额、日成交量与末收复算；对照来源的股、手、元等单位。", r"成交额的单位|实际成交额|收盘价乘量"),
    Rule("sample_risk", "result", 4, RISK,
         "使用题定价格序列和首日前一交易日基准计算日收益；按要求计算均值、样本波动率与指定年化交易日系数，保留未舍入值供后续检验。",
         "检查首日基准，逐日复算收益、样本标准差和年化。", r"前一交易日收盘|首日往前补|250\s*(?:日|个交易日)"),
    Rule("outliers", "result", 2, OUTLIERS,
         "以题定日收益、均值和未舍入样本标准差作异常计数，核对与阈值相等时的归类。",
         "逐日比较绝对离差及题设阈值，复核异常日与计数。"),
    Rule("direction_counts", "result", 5, DIRECTION,
         "按题设分别比较收盘与开盘、收盘与有效昨收，计算各类阳线、真实上涨及假阳假阴的天数和指定合计。等值只影响对应比较，首日使用题定基准。",
         "用原始价与有效昨收或除权参考价逐日复算，覆盖平价边界。", r"严格大小分类|不复权四价及|有效昨收"),
    Rule("quadrants", "result", 5, QUADRANTS,
         "按题设使用有效昨收和前一交易日成交量划分四象限，首日补基准并检查等值、总数与分母。次日统计只用题定可观察信号集，按要求处理分母为零。",
         "逐日重算四格与次日信号，覆盖窗尾和等值。", r"不涨/不增|首日所需比较数据;;没有可观察信号|观察区间内"),
    Rule("position_constraints", "result", 5, POSITION,
         "按题面给定的持仓、现金、目标权重和期末估值价重算净资产、交易量和交易前后权重，执行有符号交易、整手取整、现金与非负持仓约束和费用规则。",
         "用题定估值价复算，核对向零取整与买卖边界。", r"\d+\s*股股票|向零取整|现金交易使用|费用忽略"),
    Rule("quarantine", "result", 5, QUARANTINE,
         "保留原始、隔离及最终记录。按题给的容差、OHLC 关系、成交量和重复/冲突日期规则构造可用序列；按要求统计异常与清洗前后变化，清洗前值仅作机械对照。",
         "逐行对照原始、隔离、最终及图中数据，测试等值边界、同日冲突、零量与无异常。", r"1e-0?\d|最低价压在;;零成交量;;无法比较;;没有发现异常|如实写[0０]"),
    Rule("aggregation", "result", 2, WEEK,
         "从同一日线按题定时间分组汇总，组内开取首、高取最大、低取最小、收取末、量求和。按要求验证时区、聚合日期、截断组和窗外行处理。",
         "重算一个完整组和首尾组。", r"首尾周|不补区间外;;周日期"),
    Rule("basis_switch", "interaction", 4, MODES,
         "实操切换指定报价口径。逐一检查题面要求的蜡烛、统计、查询、明细和导出状态；选有价差的日期复核，并往返切换。",
         "记录切换两态和导出或查询样本。"),
    Rule("range_brush", "interaction", 4, r"框选|选区",
         "实际框选两个不同窗口，验证选区边界与题设要求的统计值及日期同步；以选中逐日行重算。",
         "对照操作前后选区和统计输出。", r"多少股|最大量出在哪天"),
    Rule("event_focus", "interaction", 4, FOCUS,
         "按题定指标、排序和数量定位事件，实际逐个打开并核对前后交易日窗口，以及日期边界。",
         "重算跳空与排序，检查点击状态及窗口。", r"隔夜跳空"),
    Rule("period_switch", "interaction", 4, WEEK + "|" + MONTH,
         "往返切换题面指定的周期或月份。需要重算或更换粒度的蜡烛、成交量、指标、悬浮和明细随之更新；要求保持原窗口或日频的值保持一致。",
         "记录切换前后可见日期、结果与明细。", r"日频原区间|切过去就重算|日周切换后"),
    Rule("hover", "interaction", 3, HOVER,
         "实际悬停图中多个交易日，题面明确要求的字段与命中日期/蜡烛一致，可清晰读取；若要求跨图准星或提示联动，检查主副图指向同一时间索引。",
         "在首、中、尾和缩放后操作，核对提示文本与实际行情。"),
    Rule("range_controls", "interaction", 3, RANGE,
         "实际操作题面指定的范围控件、缩放或拖动，核对可视窗口边界。题设指定滚轮、滑块、底部导航或双图同步时分别验证。",
         "记录操作前后可见首末交易日与对应图层。"),
    Rule("recheck", "evidence", 3, DETAIL,
         "提供题面要求可核查的明细或导出及复算输入，图、逐日明细与正文的范围、单位和关键数值一致。",
         "抽查表头、边界、行值和导出；对照原始证据和实际复算。"),
    Rule("sources", "evidence", 2, SOURCE,
         "按题设注明可定位的取数来源、取数时间、行情字段、价格单位或口径及缺失情况。声称采取的核验有对应证据。",
         "对照用户可见说明、来源返回的字段和时间，核查已报告及未报告的缺口。"),
    Rule("visual_detail", "visual", 2, PLOT + "|" + STYLE + r"|图上标注每日",
         "落实题面指定的图层、配色、布局、图表标注和表格格式，使关键信息可读。蜡烛方向与日涨跌标签分别采用题定的参照系；副图与主图按同一时间轴对齐。",
         "对照初始和窄视口页面，查摘要、量价图、配色、图例、标注、刻度和明细。"),
]


def matches(pattern, text):
    return bool(pattern and re.search(pattern, text, re.I))


def requested(pattern, query):
    for match in re.finditer(pattern, query, re.I):
        prefix = query[max(0, match.start() - 10):match.start()]
        if not re.search(r"(?:无需|不必|不要求|不需要|不用)(?:是|支持|做|提供|添加|能|可以|使用|实现|有|做成)*$", prefix):
            return True
    return False


def clauses(query):
    return [part.strip() for part in re.split(r"(?<=[。；！？!?])|\n+", query) if part.strip()]


def locate(parts, patterns, max_per_pattern=2):
    """Choose verbatim excerpts for each distinct piece of the requirement."""
    indices = set()
    for pattern in patterns:
        matched = [i for i, text in enumerate(parts) if matches(pattern, text)]
        if len(matched) > max_per_pattern:
            matched = sorted(matched, key=lambda i: (-len(re.findall(pattern, parts[i], re.I)), -len(parts[i]), i))
        indices.update(matched[:max_per_pattern])
    return sorted(indices)


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def generate(query, task_id=None):
    if not isinstance(query, str) or not matches(CHART, query):
        raise ValueError("expected a nonempty K-line or candlestick query")
    parts = clauses(query)
    emitted = []
    covered = set()

    def emit(rule_id, text, evidence, indices, dimension=None, weight=None):
        if not indices:
            indices = locate(parts, [CHART], max_per_pattern=1)
        covered.update(indices)
        anchors = "；".join("题面「" + parts[i] + "」" for i in indices)
        criteria = {
            "type": "gated" if dimension is None else "non-gated",
            "item": text,
            "anchors": anchors + "\n复核依据：" + evidence,
        }
        meta = {"id": rule_id, "office_index": len(emitted)}
        if dimension is not None:
            meta.update(dimension=dimension, weight=weight)
        emitted.append((criteria, meta))

    web = requested(r"(?<![a-z])HTML(?![a-z])|网页|页面", query)
    emit(
        "html_candlestick" if web else "main_candlestick",
        "交付的 HTML 主页面可打开，并实际显示题面所涉标的的可用 K 线主图。"
        if web else "交付可查看的 K 线主图，包含题面所涉标的，并使用题设交付形式。",
        "打开正式交付，确认主图显示实际蜡烛和可读取的行情范围。存在文件或空容器不构成通过。",
        locate(parts, [CHART, r"交付.*(?:HTML|网页)"]),
    )
    offline = requested(r"离线", query)
    single = requested(r"单文件", query)
    if offline or single:
        emit(
            "offline_self_contained" if single else "offline_render",
            ("只携带指定单文件，按题设环境打开后可显示主图。" if single
             else "在断网环境可打开正式交付并显示主图。"),
            ("将单文件单独放入临时目录" + ("并断网" if offline else "") + "后再打开。"
             if single else "断网打开交付，可使用随包提供的相对资源。"),
            locate(parts, [r"单文件|离线"]),
        )

    emit(
        "market_scope",
        "核查证券身份、市场和题定日期范围。用可追溯的行情证据比对日期与原始 OHLCV，确认观察窗仅使用实际交易日，并如实处理缺失、日期冲突和预热数据。",
        "对照题面和可定位的源行情，核对首末、窗口内部和公司行动边界。",
        locate(parts, [DATES, r"\d{4}年\s*\d{1,2}月|(?<![a-zA-Z0-9])[A-Z0-9]+\.[A-Z]{1,5}(?![a-zA-Z0-9])", r"实际交易日|实际按证券交易日|纽约当地交易日|观察窗|标的是"]),
        "market", 5,
    )
    for rule in RULES:
        if rule.id == "window_return" and matches(RECOVERY, query):
            continue
        if rule.id == "extrema" and matches(QUARANTINE, query) and not matches(
            r"极值标注|气泡|最低价(?:是哪天|取观察)", query
        ):
            continue
        applies = requested if rule.dimension == "interaction" else matches
        if applies(rule.trigger, query):
            emit(
                rule.id, rule.item, rule.evidence, locate(parts, [rule.trigger, *rule.context.split(";;")]),
                rule.dimension, rule.weight,
            )

    result_patterns = [rule.trigger + ("|" + rule.context.replace(";;", "|") if rule.context else "")
                       for rule in RULES if rule.dimension == "result"]
    extra_calculations = [
        i for i, part in enumerate(parts)
        if matches(EXTRA_CALCULATION, part)
        and not any(matches(pattern, part) for pattern in result_patterns)
        and not matches(PLOT + "|" + STYLE + "|" + SOURCE, part)
    ]
    if extra_calculations:
        emit(
            "additional_calculation",
            "逐项交付题面明确要求的附加计算，按指定参数、窗口、分母和单位复算，"
            "给出可用于核查的中间值与结果。",
            "用独立数据或已核对的逐日输入重算题面原文要求。",
            extra_calculations, "result", 3,
        )

    residual = [i for i, part in enumerate(parts) if i not in covered and matches(RESIDUAL, part)]
    if residual:
        emit(
            "other_explicit_requirements",
            "核对以下题面补充要求是否有观测证据。已经在其他评分项核查的同一要求和根因只计一次。",
            "逐句对照题面和可见交付，定位实现或缺漏证据。",
            residual, "evidence", 1,
        )

    emit(
        "visual_integrity",
        "在题设使用方式下，蜡烛实体与影线、必要标注、轴单位、图例和交付文字清楚可辨。检查实际遮盖、重叠、误读或裁切，按对任务的影响分级。",
        "查看默认显示和边缘，按题意操作缩放或悬停，用截图或位置举证。",
        locate(parts, [CHART, STYLE], max_per_pattern=1),
        "visual", 4,
    )

    office = [criterion for criterion, _ in emitted]
    reward = {
        "query_id": task_id,
        "query_sha256": digest(query),
        "rubrics_sha256": digest(json.dumps(office, ensure_ascii=False, sort_keys=True)),
        "required_floor": [m["id"] for criterion, m in emitted if criterion["type"] == "gated"],
        "items": [m for criterion, m in emitted if criterion["type"] == "non-gated"],
        "gate_positions": {
            m["id"]: m["office_index"] for criterion, m in emitted if criterion["type"] == "gated"
        },
    }
    return {"task_id": task_id, "query": query, "rubrics_optimized": office}, reward


def write_file(path, data):
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=path.parent, delete=False) as handle:
            temp_path = Path(handle.name)
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        temp_path.replace(path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", type=Path, help="a query .txt, or a directory of query .txt files")
    parser.add_argument("--output", type=Path, help="office-format JSON file, default stdout")
    parser.add_argument("--reward-map", type=Path, help="optional companion file for score_kline.py")
    args = parser.parse_args()
    try:
        batch = args.query.is_dir()
        paths = sorted(args.query.glob("*.txt")) if batch else [args.query]
        if not paths:
            raise ValueError("the query directory contains no .txt files")
        bundles = []
        tasks = []
        for path in paths:
            try:
                bundle, mapping = generate(path.read_text(encoding="utf-8-sig").strip(), path.stem)
            except ValueError as exc:
                raise ValueError(f"{path.name}: {exc}") from exc
            bundles.append(bundle)
            tasks.append(mapping)
        outputs = [path.resolve() for path in (args.output, args.reward_map) if path is not None]
        if len(outputs) != len(set(outputs)) or set(outputs) & {path.resolve() for path in paths}:
            raise ValueError("output files must be distinct from each other and from the inputs")
        data = bundles if batch else bundles[0]
        if args.output:
            write_file(args.output, data)
        else:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        if args.reward_map:
            write_file(args.reward_map, {
                "rubric_version": VERSION,
                "dimensions": DIMENSIONS,
                "ratings": RATINGS,
                "caps": CAPS,
                "tasks": tasks,
            })
    except (OSError, ValueError) as exc:
        parser.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    main()
