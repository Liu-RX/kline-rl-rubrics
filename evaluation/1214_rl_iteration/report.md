# K 线 RL rubrics 与评测管线迭代复测

日期为 2026-12-14。调试集和留出对照各 9 题、45 份已有产物。生成端只接收原始 query 和固定质检资料，沿用办公类的 type、item、anchors 格式。评分主模型为 deepseek-v4.1-flash-1017，文本和视觉回执失败可用 Gemini 3.8 Flash 或 Qwen4 Max 重试。九道留出题此前已参与历史审阅，部分样本在本轮独立复核后用于定向补跑。本轮用这批题验证回归和剩余错判。 [数据划分](../expanded/split.json) · [工作流](../../docs/kline_rl_workflow.md)

## 结果

| 数据 | 产物 | 有效评分回执 | 确定分数 | 待核产物 | 待核条目 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 调试集 | 45 | 45 | 36 | 9 | 11 |
| 留出对照 | 45 | 45 | 35 | 10 | 17 |

留出对照首轮有 24 份确定分数、43 个待核条目。采用定向复测回执后有 35 份确定分数、17 个待核条目，其中 9 个交互、3 个结果、3 个来源及交付证据、2 个视觉条目。汇总索引记录每份产物使用的回执，已经核对回执与冻结 rubric 的 SHA-256。 [汇总索引](audit_summary.json) · [调试 rubrics](dev_verified_rubrics.json) · [留出 rubrics](holdout_final_rubrics.json)

完成交付的生成轨迹每组各 31 次模型调用、4 次按需 Serper 请求，单题最多 4 次模型调用。调试集 4 次 Serper 中 2 次超时，留出集 4 次均返回搜索线索。NEE 的初次生成诊断遇到连续网关超时，采用独立成功重试的生成轨迹；诊断尝试计在最终生成轨迹统计之外。生产上限依然是每题 20 次模型调用、8 次 Serper 请求。 [调试生成轨迹](dev_generation.json) · [NEE 重试](nee_generation.json) · [留出生成轨迹](holdout_generation.json)

## 通过的重点回归

- **金融口径与归因。** WMT r02 的 03-20 单日因子问题归在行情项，受影响的回撤和附表归入同一根因，框选功能按实测结果通过。WMT r05 的系统性倒置仍封顶 35 分。NKE r04 的 Q3 链式收益 −12.85% 与按披露口径的独立复算相符，季度项通过。NVDA 各产物的默认原始价与切换后前复权价均按各自口径比较。 [WMT](dev_verified_scores/kline_05.json) · [NKE](dev_verified_scores/kline_07.json) · [NVDA](holdout_overlay_scores/kline_04.json)
- **交互与视觉。** 南山铝业 r01 实际拖动滑块后，主副图的交易日期同步变化，滑块项通过；副图用万手展示仍独立扣分。儒意 r04 滚轮清空主图仍封顶 75 分。NKE r02 的首个跳空详情默认展开，切走再回点后核对到 11 个交易日。AMZN 五份均取得真实月度截图，r05 两处必需极值标签空白判视觉失败，整份 90 分。 [南山铝业](dev_verified_scores/kline_extra_K02.json) · [儒意](dev_verified_scores/kline_extra_K01.json) · [AMZN](dev_verified_scores/kline_08.json)
- **主交付门槛。** NVDA r04 在默认桌面打开时画布保留 300×150 缓冲区，日期轴在可绘范围外。改变视口后才出现完整蜡烛与日期轴，复判为 0 分。JPM／BAC r01 的悬停运行时错误另属关键操作失败，主图初始可读，最终封顶 75 分。 [NVDA 门槛复测](holdout_gate_scores/kline_04.json) · [JPM／BAC 回执](holdout_overlay_scores/kline_10.json)
- **导出、布局与回执。** NVDA 五份的原始和前复权文件均实际下载，r01 两态均有 229 行与表头列数不符，导出项扣分。JPM／BAC 的并列画布和切换标的都补到了 BAC 画面，首屏指标使用未滚动截图。光环新网 r04 的首周 5 个交易日、末周 2 个交易日，周聚合通过。文本 JSON 回执失败时按小组重试，已完成的视觉和文本子回执可复用。 [NVDA 下载取证](holdout_overlay_evidence/kline_04__r01.json) · [JPM／BAC 布局取证](holdout_overlay_evidence/kline_10__r03.json) · [光环新网](holdout_link_scores/kline_extra_K05.json)

## 仍影响训练分数的问题

1. **金融计算的日期绑定仍会错。** 中金岭南 K06 r05 的 06-16 MA5 为 7.46，06-22 为 8.08，与供应商留存序列逐日复算一致。模型仍将两天交叉对比，给均线和浮窗两项重复扣分。将行情及计算项的数值验收直接绑定到标的、交易日期、口径和字段，优先解决这类已经给出确定分数的错误。 [K06 回执](holdout_link_scores/kline_extra_K06.json)
2. **联动、日期格式与实际控制组合仍有缺口。** 中金岭南 r05 的底部拖动和跨区准星已核实通过。K07 r02 的回执在两处对同一联动给出相反描述，独立浏览确认上下贯穿，仍需进一步核验判分合成。K08 r04 的范围滑块独立复验可用，管线仍待核。NVDA r05 的悬停使用中文年月日，人工重放可读到 OHLCV，现有通用日期识别仍会漏采。 [K07 回执](holdout_link_scores/kline_extra_K07.json) · [K08 回执](holdout_link_scores/kline_extra_K08.json) · [NVDA 回执](holdout_overlay_scores/kline_04.json)
3. **可信区间应保留。** NEE 的取数日期、价格回报和含息回报均可核对；调试集五份 NEE 的供应商留存数据可复算，公开网页取得实际日线序列的证据仍不足。WMT r04 的附表可做内部比较，题设标的的冻结行情缺失，前复权项继续待核。 [NEE](dev_verified_scores/kline_extra_K04.json) · [WMT](dev_verified_scores/kline_05.json)

独立复核覆盖调试和留出两组共 90 份结构化回执的检查，并对上述高风险样本重开网页或读冻结源计算。没有人工真值用于排名对照，回执中的 A–E 是匿名分配。留出待核下降和封顶回归通过可以支持继续做影子评分。出现可复现的确定分误扣时，正式 RL 奖励仍需后续验收。
