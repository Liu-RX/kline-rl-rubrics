# 正式评分集成与回归

正式入口是 `run_agent.py --standalone` 的八类评测和 `experiments.qc.eight_run.stage('final')` 的归档评测。二者都在 mandatory.finish 后调用 formal_reward.finalize。历史对照、legacy 和只做探针的入口保留。运行时不读人工反馈或 blind50_refs.json。报告在 evaluation/v2/qc/crossover/formal_batch/index.html。

## 判分

保留 preReview 和原始日志。confirmed 逐条记录错误、等级、对应的正式 rubric 编号及改判前后分值。levels 按客观项在前、视觉项在后的编号输出每条被扣分规则的最高严重度。severity 取全页最高等级，无损失为 OK。advisory 保留未经证实的平移及读数告警。reversals 保存因明确反证撤销的主图缺失或股手换算误判。impact 保存原始取证，包括 finance.inputs、checks、计算序列和比较结果。原模型未被新增检查覆盖的损失按理由、客观项和视觉项原分估级，尚未逐项重新裁定。

* S0 包括核心计算错误、行情消失、拖选统计持续丢失。
* S1 包括大面积遮挡、缩放读数错误、周期或复权状态错误、局部指标错误及有替代途径的拖选失效。
* S2 包括局部的汇总、表述、比例差异和视觉轻微损失。

优先匹配唯一相关客观项，否则归到对应交互类别或任务一致性。S0/S1 目标行置零，S2 扣到半分。同一行多项取最低值，已为零不叠扣。使用原始客观项与视觉均分权重，无额外封顶。存在同一缺陷跨不同规则重复描述的风险，未做自由文本根因聚类。

## 金融复算

Agent 的 calculate 工具支持 list、summary、ma、drawdown、return、volatility 和 repo_days。输入按 series、字段、起止日、last 行数选择，均线用 window，tail 只截输出。工具不运行网页脚本或模型提交的代码。交付复核还会独立执行能解析的计算并比较网页声明，无需 Agent 主动调用。支持常见 JS 字面量或 JSON 日期序列，数值数组缺乏字段证据时不猜成交量。不能处理任意动态程序。普通周规则不处理额外假期；相关依据见[上交所计息说明](https://www.sse.com.cn/aboutus/mediacenter/hotandd/c/c_20170519_4313753.shtml)。

没有唯一可比输入、口径不明或没有明确展示值的检查维持模型判断。financialEvidence 的状态仅代表是否执行过复算，不担保所有金融指标或外部来源可靠。没有增加实时行情依赖。

## 实验

固定 50 份原模型评分，formal1 和 formal2 各重跑一次浏览器。formal3 在字段处理和反证检查修订后复跑 17 份，其余沿用 formal2。integrated 为最终版本。只在报告阶段对齐之前 23 条已确认问题。原评分命中 2 条，接入专项后 14 条，再接入金融后 20 条。福斯特 MA10 是额外发现，未计入原分母。两项纠正分别有渲染与计量证据。6 份严重问题产物仍得 90 分以上。

formal_batch 使用 6 份旧产物重新生成规则，5 份金融产物沿用上轮生成的规则，11 份均重新跑模型评测、交互和判分。该批评分期间归档 Agent 的提示拼接曾截掉 calculate 工具描述，但结尾独立复算正常执行。修正后用 tool_smoke 重新跑了 4 份自主工具测试，3 份主动调用了工具。模型尝试用 5 行算 20 日均线时工具拒绝，随后补充了 tail 说明。该批结果与固定回放不能混算。

在项目根目录执行 `.venv/bin/python -m unittest test_finance_tool test_formal_reward experiments.qc.test_mandatory experiments.qc.test_impact experiments.qc.test_impact_controls experiments.qc.test_impact_consistency`。本机留有归档时，可用 `.venv/bin/python -m experiments.qc.formal_replay 新阶段名` 跑全部页面，用模块中的 score 函数传入新输出名和阶段名汇总。用 `.venv/bin/python -m experiments.qc.formal_report` 重建本轮看板。独立评测的批次按 formal_batch 模块 start、agent、visual、final 依次执行，重跑需使用新目录以隔离已有缓存。
