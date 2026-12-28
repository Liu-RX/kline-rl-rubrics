# 工具有效性回归

正式 Agent 的工具记录新增 validity。截图仅代表已采集，计算工具分别报告 computed、listed、unverified 和 failed。正式专项检查在 impact.coverage 下写出 overlayMeasurement、financeMeasurement、interactionMeasurement。框选已响应不代表所选区间准确，平移未执行会记为 not_run。

遮挡计数按量柱和蜡烛分别验证。至少五个候选量柱、横向覆盖至少 45% 图宽，且与可用规则序列的数量差异不超过较大值的 20%。当量柱不足五根时允许使用至少六个点的独立蜡烛序列。悬停前后分母必须一致，至少两个不同横坐标才允许按计数判罚。这些属于工程启发式过滤，不能保证图元语义准确。不可用的计数写为 null。独立的浮窗面积判据仍保留。

计数不足且未触发原遮挡判罚时，比较初始图和三个额外位置的截图。候选及排除结论必须引用至少两个横坐标，引用无效重试一次。视觉候选进入 advisory，不改变分数。未定位图表时仅记录未核实。

## 回归

在本地已有 sealed50 数据的环境中运行 `.venv/bin/python -m experiments.qc.validity_replay`，然后执行 `.venv/bin/python -m experiments.qc.validity_report`。可用 --refresh-review 复用图片重新补查。报告位于 evaluation/v2/qc/crossover/sealed50/validity/index.html。

仅重新执行浮窗专项和截图复核。50 页中 25 页两项计数均可用，7 页只有一项可用，18 页均未核实。旧专项 11 页命中全部保留。22 页补查，1 页候选，10 页未见严重遮挡，11 页无法核实。已知的三份漏检均被标记为无法可靠计数，仅通富微电得到补查候选。亿联网络调整引用要求前后给出了相反的视觉判断，不能凭此类结论自动处罚。120 次历史计算日志重放中 61 次返回计算值，16 次仅列出序列，36 次无可用序列，7 次报错。

运行 `.venv/bin/python -m unittest test_tool_validity` 检查计数分母、真实零值、图元丢失、补查证据与扣分隔离。
