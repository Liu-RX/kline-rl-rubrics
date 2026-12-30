"""Query-applicable product QC obligations and their single scoring owners."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Check:
    id: str
    rule: str
    scope: str
    dimension: str
    owner: str
    item: str
    anchors: str
    method: str
    states: tuple = ()


ADJUSTED_PRICE_SCOPE = (
    r"前复权|后复权|除权|有效昨收|拆股|复权(?:价|因子|报价|方式)"
)
RAW_ONLY = re.compile(r"(?:原始价|不复权|未复权).{0,16}(?:别|不[得要能]|禁止|避免|未).{0,8}(?:标|称|写|表述).{0,6}(?:前|后)?复权价")


CHECKS = (
    Check("usable_delivery", "V01", "", "delivery", "", "", "", "browser.initial_render"),
    Check("trading_window", "F01", "", "market", r"标的|交易日|观察窗|日期",
          "行情标的、实际交易日与窗口符合题设。",
          "对照标的和实际交易日期集合，核对起讫及中间缺口。区间外的预热、前收与锚点仅作计算依据。",
          "market.trading_dates"),
    Check("market_provenance", "F03", "", "evidence", r"来源|取数|原始文件",
          "所用行情的来源可追溯，缺失如实说明。",
          "核对声明的来源响应、标的、时间和字段。按题设确认来源渠道和交付要求，实质证据不足时待核。",
          "market.provenance"),
    Check("adjustment_inputs", "F02", ADJUSTED_PRICE_SCOPE, "market", r"复权|有效昨收|原始价|价格口径",
          "复权、原始价格和有效昨收按题设口径使用。",
          "抽查基准日、因子变化两侧及普通交易日。统一标的和日期，区分原价、复权价、有效昨收和现金估值。",
          "market.adjustment_reference"),
    Check("cross_delivery_adjustment", "F02", ADJUSTED_PRICE_SCOPE, "evidence",
          r"跨文件口径|因子变更日期|复权声明一致",
          "交付中的复权因子、变更日期及相关公司行动声明与行情证据一致。",
          "对照页面、数据和实际提供的正式说明。核对复权因子变更日与同标的冻结序列，注明局部说明错误。"
          "没有单独因子或事件声明时按已提供的跨载体价格口径验收。源报价同一错误导致的附表、指标和说明差异集中归因。允许将说明直接放在页面。",
          "delivery.adjustment_claims"),
    Check("calculation_precision", "F04", r"回报|回撤|收益|统计|均线|MA\d|乖离|VWAP|极值|涨跌幅|股数", "result",
          r"复算|计算|均线|收益|涨跌幅|VWAP|回撤|乖离|修复率",
          "题设派生结果按完整精度与明确口径复算。",
          "独立核对中间量、分母、符号及单位，比较同标的同日同字段的值。局部舍入与核心结论错分级，一处根因只扣一次。",
          "market.recomputed_metrics"),
    Check("price_return", "F05", r"区间.{0,15}(?:涨跌幅|收益|回报)|首末.{0,12}收盘|价格回报|月收益", "result", r"首末|区间.{0,6}(?:涨跌|收益|回报)|价格回报|端点",
          "收益按题设端点和分母计算。",
          "以同口径行情复算；题面明确首末收盘时按首收为分母，切换后需保持或重算的结果依题意核对。",
          "market.return_by_period"),
    Check("drawdown", "F05", r"回撤", "result", r"最大回撤|峰.{0,8}谷",
          "回撤以题定序列按运行峰谷顺序复算。",
          "核对峰、随后谷、日期、符号及并列处理。收盘回撤不用日内极值，恢复指标按题面公式。",
          "market.drawdown_by_period"),
    Check("extremes", "F05", r"最高|最低|高低点|极值|高点|低点", "result", r"最高|最低|高低点|极值",
          "题设最高最低取对应字段并落到真实交易日。",
          "区分 high/low、收盘及其他题定字段，核对日期和并列规则。数值正确性和图上可读性分别验收。",
          "market.extremes"),
    Check("moving_average", "F06", r"均线|MA\s*\d+", "result", r"均线|MA\s*\d+|预热",
          "所需均线使用足量窗外日期且可复算。",
          "把题定预热量和每条均线的采样窗口分别核对。以未舍入同口径序列复算首日和至少一个中间交易日。",
          "market.moving_average_by_date"),
    Check("adjusted_return_comparison", "F07", r"含股息调整|现金股息再投资|含息回报|股息调整.{0,15}差多少",
          "result", r"调整价回报|含息|含股息|股息调整|百分点",
          "价格回报、含息回报和百分点差分别核验。",
          "复算各自实际端点价格、差值和公司行动生效日。候选填写的两个数彼此可相减不足以证明其正确。",
          "market.price_and_total_return"),
    Check("cleaning_classification", "F08", r"清洗|异常行|隔离|去重|同日冲突|负成交量|零成交",
          "market", r"清洗|异常|隔离|重复|零成交|负量",
          "各类异常行按题设规则隔离。",
          "分别检查适用 OHLC、容差、零负成交量、精确重复和同日冲突。自然无异常时按实际规则证据核查边界。",
          "market.raw_checks"),
    Check("cleaning_lineage", "F08", r"清洗|异常行|隔离|去重|同日冲突|负成交量|零成交",
          "evidence", r"原始文件|隔离记录|清洗前后|原始表|最终使用数据",
          "清洗前后记录与原始、隔离、最终数据可互核。",
          "区分表头、物理行、可解析记录与有效交易日。核对机械对照和有效序列在题设窗口中的去向，不重复计同一异常。",
          "delivery.cleaning_lineage"),
    Check("volume_share_unit", "F09", r"成交量单位\s*(?:为|是|用)?\s*股", "market",
          r"成交量.{0,8}(?:单位|股)|量能副图",
          "图表成交量按题设用股，浮窗手数按题设另验。",
          "实测读出副图刻度、轴名及明细列名。万股属于股的尺度；用手代替股须扣此项。题设另要手数的浮窗按100股一手验收。",
          "browser.volume_axis_unit"),
    Check("units_and_ratios", "F09", r"成交量|OHLCV|成交额|股数|百分|归一化|VWAP|标准差|收益|回报|回撤",
          "result", r"单位|比例|汇总|成交量|VWAP|波动率|收益|回报|涨跌幅|回撤",
          "量纲、汇总与比例按题设区分。",
          "核对成交额单位、百分数与百分点、分母和精度。成交量计量单位有独立判据时由该项负责。",
          "market.units_and_display"),
    Check("state_sync", "I01", r"切换|按月份|月度视图|原始报价与前复权|日线周线",
          "interaction", r"切换|月度|按月|聚合|报价",
          "切换后图、统计及题定明细或导出与当前状态同步。",
          "选择切换后会变化的日期验证实际状态。按题设区分须同步重算和须保持不变的字段。",
          "browser.state_transitions"),
    Check("zoom_pan", "I02", r"缩放|放大|滚轮|拖动|拖拽|滑块|平移", "interaction", r"缩放|放大|滚轮|拖动|拖拽|滑块|平移",
          "所需缩放或平移能实际改变观察范围。",
          "操作题设控件，核对动作前后日期范围；题面只要求缩放时接受等价可用操作，无法复现保留待核。",
          "browser.range_controls"),
    Check("hover", "I02", r"悬停|鼠标停|悬浮|浮窗|OHLCV提示|十字", "interaction", r"悬停|悬浮|浮窗|提示|十字",
          "悬停能定位交易日并提供题定字段。",
          "首中尾多点实测，同日逐字段核对题设 OHLCV、指标、联动和边缘可读性。采样未触发先区分证据和缺陷。",
          "browser.hover_samples"),
    Check("selection", "I03", r"框选|跳空.{0,22}(?:点开|前后各)|点开.{0,14}跳空", "interaction",
          r"框选|点击|点开|跳空.{0,10}(?:展开|上下文)",
          "选区或事件回看按实际日期窗口呈现。",
          "至少选两个不同窗口或实际点击不同事件，核对上游序列、统计日期与事件上下文。",
          "browser.selection_or_events"),
    Check("readable_plot", "V01/V02", "", "visual", r"蜡烛.{0,18}影线|实体与影线|图形可辨",
          "蜡烛实体和影线真实可读。",
          "检查实际绘制与价格尺度。空心属合法样式。缺可靠图形证据时待核，不能仅凭 DOM 节点或探针报错判断。",
          "vision.plot_structure", ("default",)),
    Check("extreme_markers", "V02",
          r"(?:图上|图中|图内|标出|标注|标记|气泡).{0,22}(?:最高|最低|高低点|高点|低点|峰谷|极值)|(?:最高|最低|高低点|高点|低点|峰谷|极值).{0,24}(?:图上|图中|图内|标出|标注|标记|气泡)",
          "visual", r"(?:最高|最低|高低点|高点|低点|峰谷|极值).{0,20}(?:标注|标签|气泡|图内)|(?:标注|标签|气泡|图内).{0,18}(?:最高|最低|高低点|高点|低点|峰谷|极值)",
          "题设要求的高低点在对应蜡烛位置有可读的图内标记。",
          "查看对应实体上的日期和标记。标注缺失或不可读时此项失败。局部轻微重叠按部分通过。口径切换后按当前价格和可视日期核对。",
          "vision.extreme_markers", ("default",)),
    Check("axis_overlays", "V02", "", "visual", r"遮挡|裁切|坐标轴.{0,18}(?:图例|刻度|可读)|标签.{0,8}可读",
          "坐标轴、图例及图内必要标注可读，彼此及与数据图形无实质遮挡。",
          "同时看默认和 760px 验收视口，并核对题设的实测交互后画面。检查坐标轴和图例文字有没有被画布边界、蜡烛、量柱或统计框挡住，"
          "并检查标签是否反向遮住关键信息。核对交互后的图例和提示是否露出无效占位字样或标记源码。保留正确同组背景，忽略已离开当前视窗的区间极值。"
          "仍可阅读的局部遮挡判部分通过；必需读数不可读取判失败。",
          "vision.axis_labels_and_overlap", ("default", "narrow")),
    Check("volume_sync", "V03", r"量柱|量能副图|成交量柱|成交量副图|量价|成交量.*对齐", "visual",
          r"成交量.{0,12}(?:同一时间轴|对齐)|量柱.{0,14}(?:对齐|同)|量价",
          "价量图使用同一交易日期作横向对齐。",
          "在实际布局及题定切换状态核对两图的对应日期、量纲和标签。",
          "vision.volume_alignment", ("default",)),
    Check("candle_color", "V03", r"涨跌配色|红涨绿跌|绿涨红跌|红阳绿阴|颜色|阳线|阴线|蜡烛方向",
          "visual", r"蜡烛.{0,15}(?:颜色|方向|着色)|绿涨红跌|红涨绿跌|红阳绿阴",
          "蜡烛按开收盘方向并按题设配色。",
          "抽查能区分开收关系的日期与平盘。切勿把相对昨收的每日涨跌率当作蜡烛方向。",
          "vision.candle_color"),
    Check("daily_label_color", "V03",
          r"(?:图上|图内|图中).{0,10}(?:标注|显示|呈现).{0,16}(?:每日|逐日|日)?(?:涨跌幅|日收益)",
          "visual", r"涨跌幅标签.{0,22}(?:正负|配色)|(?:正负|配色).{0,22}涨跌幅标签",
          "图内日涨跌幅标签的颜色与其自身正负一致。",
          "选日涨跌正负与蜡烛开收方向相反的日期核对标签颜色。按题设或图例语义判定。未要求也未额外显示标签时无此子项缺陷。",
          "vision.daily_return_sign", ("default",)),
)


def applicable_checks(query):
    price_requirements = RAW_ONLY.sub("", query)
    return [
        check for check in CHECKS
        if re.search(check.scope, price_requirements if check.rule == "F02" else query, re.I | re.S)
    ]


def bind_coverage(query, office, gates, items):
    plan = []
    for check in applicable_checks(query):
        if check.dimension == "delivery":
            if not gates:
                raise ValueError("QC coverage requires a usable-delivery gate")
            owner = next(iter(gates))
        else:
            owners = {
                "market_provenance": {"market", "evidence"},
                "volume_share_unit": {"market", "evidence"},
            }.get(check.id, {check.dimension})
            candidates = [row for row in items if row["dimension"] in owners
                          and re.search(check.owner, office[row["office_index"]]["item"], re.I)
                          and not (check.id == "daily_label_color" and any(
                              bound["check_id"] == "candle_color" and bound["item_id"] == row["id"]
                              for bound in plan))]
            if check.id == "hover":
                candidates.sort(key=lambda row: not bool(re.search(
                    r"悬停|悬浮|浮窗|提示框|tooltip", office[row["office_index"]]["item"], re.I)))
            matched = next(iter(candidates), None)
            if matched is None:
                position = len(office)
                matched = {"id": f"r{position+1:02d}", "office_index": position, "dimension": check.dimension, "weight": 2}
                items.append(matched)
                office.append({"type": "non-gated", "item": check.item, "anchors": check.anchors})
            else:
                office[matched["office_index"]]["anchors"] += f" 质检验收：{check.anchors}"
            owner = matched["id"]
            if check.id == "daily_label_color":
                candle = next((bound["item_id"] for bound in plan if bound["check_id"] == "candle_color"), None)
                candle_item = next((row for row in items if row["id"] == candle), None)
                if candle_item is not None:
                    office[candle_item["office_index"]]["anchors"] += " 图内涨跌标签的配色由独立条目验收，此条只核对蜡烛。"
        plan.append({"check_id": check.id, "rule": check.rule, "item_id": owner,
                     "method": check.method, "states": list(check.states)})
    return plan

# Action names are data. They never contain JavaScript, paths or selectors.
EVIDENCE_TEMPLATES = (
    ('E','range_control_present',('range_short','range_all'),('full_frame','first_date','last_date')),
    ('R','candles_visible',('zoom_in','hover_sample'),('body_wick','ohlc_readout','price_axis')),
    ('C','volume_present',('compare_panels',),('last_column','neighbours')),
    ('O','annotations_visible',('inspect_markers',),('full_frame','local_crop')),
    ('U','evidence_gap',('pan_restore','edge_recheck'),('before','after','restored')),
    ('I','evidence_gap',('hover_edges','drag_compare'),('pointer','date','volume')),
)

def compile_plan(items):
    checks=[]
    for owner,when,actions,outputs in EVIDENCE_TEMPLATES:
        dimension='interaction' if owner in ('I','U') else 'visual'
        checks.append(dict(owner=owner,when=when,actions=list(actions),evidence=list(outputs),
                           items=[r['id'] for r in items if r['dimension']==dimension]))
    return dict(version=1,checks=checks)

def resolve_plan(reward):
    items=reward.get('items',[])
    expected=compile_plan(items)
    supplied=reward.get('evidence_plan',expected)
    if supplied!=expected:raise ValueError('unsupported evidence plan')
    parents={r['id']:r['office_index']+1 for r in items}
    for check in expected['checks']:
        check['atoms']=[a['id'] for a in reward.get('atoms',[]) if a['parent'] in
                        {parents[i] for i in check['items']}]
    return expected
