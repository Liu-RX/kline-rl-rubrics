# V28 合入与复跑

基线为 `6338ffb` 的 P0 终判。原有区间控件、日周和复权切换、连续悬浮遮挡、移动步数复验、脚本复算、严重证据核验、原子项、根因去重、视觉预算和封顶都继续使用。V28 提供取证方案，没有迁移淘汰逻辑。旧实验的 B、C 是 P0 的浏览器和复算模块，与本次的绘制 B、补测 C 名称相同，执行及缓存相互独立。

## 如何使用

本轮可直接使用 evaluation/v2/qc/crossover/v28_merge/verified 作为 ROOT。该目录只索引安全范围与重跑后的初判。可用 `python -c "from experiments.qc.restore_archive import verify_current; verify_current()"` 重建。

在仓库根目录执行。使用现有模型配置及安装好 Chromium 的 Python 环境。需要可用模型网关，单测和静态看板无需模型。当前回归使用 gemini-3.8-flash。对已恢复归档，使用下面两种入口。将 ROOT 替换为有 pages.json、rules/ 的可信归档根目录，KEY 为其中一条交付的键。单页入口还要求已完成 runs/KEY 下的初判和自查。批量入口末尾可以列出多个键，省略则处理清单中全部交付。

```sh
export KLINE_V28=ABC QC_OUTPUT_LIMIT=20000
.venv/bin/python -m experiments.qc.merge_batch ROOT KEY
.venv/bin/python run_agent.py --standalone --archive ROOT KEY
unset KLINE_V28
```

- 不设置 KLINE_V28 时不运行增量。A 只查区间日期，AB 增加绘制，ABC 再做定向复核。普通 `run_agent.py --standalone` 也会读取该开关。关闭后请使用新输出目录或已知基线，已写入的分数不会被改写。恢复了目录的交付仍使用真实 workspace 和最终答复。
- 批量入口以题面、交付内容、规则、计划、模型、版本和配置建立 ROOT/batches 下的独立路径，再顺序调用 eight_run 和 supplemental。单页归档入口沿用该交付已完成的初判，独立进行视觉、八类复核和正式终判，可复用同一份 P0 专项证据。公共扩展在普通与严重复核结束后判断证据是否形成新的局部损害。原奖励函数统一重算。两次独立模型评测不保证同分。
- 历史无计划的规则可编译默认计划。计划的动作与模板须完全一致。判分方忽略页面声明的任何外部动作。A、B 的新增帧以独立 E 编号进入同一个视觉打分器和根因复核器，避免破坏原视觉帧编号。C 针对前两步漏看的几何位置、双向平移或同端点步数差异，每页最多两项一轮。1 步与 28 步不同只记提议，须经 P0 的 8 与 28 步复验才可能形成步数问题扣分。普通新增项只记 S2。不得改写门槛或直接产生 S0/S1 确认。
- 评分账本中的 points 为去重后的实际扣分。一个问题映射到有效扣分行不等于额外扣了一次分。同一行有多个问题时保留全文，分值取损失最大的一项。用 uncapped 和 score 区分原始分与封顶后分。visualDelta 中初判、复核、拒绝理由和帧号可独立复查。

## 归档和本轮实验

相对目录为 `evaluation/v2/qc/crossover/v28_merge/`。保持历史目录只读。使用新目录开展新实验，避免将选样和模型缓存与本次混用。归档清单从 jinrong 的历史导出读取，查询、主 HTML 与文件内容校验摘要。只取最终回答正文。交付根限于 workspace，只有 HTML 存档时明确标记缺档，不允许读取并列的轨迹、运行日志、筛选记录。恢复操作可用 `python -m experiments.qc.restore_archive` 在新实验目录按冻结清单执行。未冻结时会读取本地 inventory.csv 选样。生成、工具和评测均不使用人工备注。

固定规则实验先在本地以 range_evidence.capture_ranges 和 drawing_evidence.capture 采集 A、B 观测，使用 `python -m experiments.qc.merge_replay A`，再按 AB、ABC 执行，C 复用 P0 的操作截图。重新生成实验调用 `python -m experiments.qc.merge_run` 的 prepare、generate、agent、visual、final、B、C、review、complete 阶段。final 设 QC_DEFER_REVIEW=1。complete 给同一次正式 P0 结果加入 ABC，避免对照组的随机重判。merge_freeze 按固定初判与复核应用修复后的证据保留及步数保护，再由 merge_match 离线逐条匹配。该实验需要已冻结的本地目录和独立复核文件。对新任务请使用上述两个正式入口。

初次归档发现部分导出目录混有非交付同级文件。通过 merge_clean 的 setup、agent、visual、final、review、complete、seal 阶段隔离重跑所有受影响的交付，复用未接触目录的题面规则、原 HTML 截图及独立 P0 专项。最终明细以 release.json 指向的结果为准。不要直接统计 full 或 regenerated 下被替换的旧文件。clean 子集用独立的后验复核记录。已用于调试的 p0fresh100 不作为独立留出集。

## 复核与回退

```sh
.venv/bin/python -m unittest test_atomic_formal test_rubric_atoms test_formal_reward \
  experiments.qc.test_geometry experiments.qc.test_visual_pass experiments.qc.test_mandatory \
  experiments.qc.test_impact experiments.qc.test_impact_controls experiments.qc.test_impact_consistency \
  experiments.qc.test_rescue experiments.qc.test_supplemental experiments.qc.test_merge
.venv/bin/python -m experiments.qc.merge_report
.venv/bin/python -m experiments.qc.check_board
```

独立复核文件 baseline_audit.json、paired_audit.json、fresh_corrections.json 和 holdout_audit.json 只在报表阶段读取。CSV 中 original 是旧 P0 自动对齐，P0 是复核口径。只按同一对象、故障和交互状态匹配实际正扣分行。疑点及另加严重补查分开统计。误扣与人工未标出的新增发现分别处理。

要在不修改当前分支的情况下检查旧代码，可用 `git worktree add --detach ../kline-p0-6338ffb 6338ffb`。原始交付、模型配置和模型缓存不在 Git 中。
