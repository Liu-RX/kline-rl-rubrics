# K 线规则覆盖与质检复核

[本地看板](dashboard/index.html) · [旧版](../harness_follow_up/dashboard/index.html) · [原子版](../atomic/dashboard/index.html)

13 题旧版共有 203 条复合规则。对照原子版 477 条客观项和 39 条主观项，发现原子版保留了大量展示字段，但弱化了同日同口径、操作后的数值变化和跨文件一致性。逐题检查详情见看板“规则变化”，可以展开合并前的原文及旧版规则。

## 处理方法

- 以同一验收对象为单位合并悬停字段、留存行情字段、时间起止、配色和极值标注。68 组按字段全部满足得 1 分。477 条原子客观项都映射到终版且各出现一次。另补充或强化 46 条客观要求，最终为 370 条客观项与 68 条主观项。
- 恢复的检查包括特斯拉周线聚合、英伟达报价切换恢复、沃尔玛二次框选联动、君正集团四象限合计、均线预热、主副图对齐和图表与留存数据同口径。外部行情真值和来源类核查继续排除。交易日检查限于交付内部明显断档，无法据此确认所有节假日。
- 未改动的客观项沿用对应 Agent 判分。新增项、悬停与明细字段组、主观项由 Gemini 3.8 Flash 查看原浏览器记录、截图、附件片段和新质检证据重评。其他同类合并项采用原 Agent 子判定的逻辑与。沃尔玛五份均按控件文字启用框选，复测两个不同区间，纠正两份点击未命中的误扣。
- 65 份共 2,190 次终版判分，均分 0.9856，8 份满分。分数仍集中在高位。只有 7 次客观判分为零，脚本不能解决行情或金融计算的外部真实性问题。

## 质检脚本

使用通用 OC 入口与 rules_v10_20261030 的 13 条规则。Windows 副本使用 Edge，禁用远程资源，移除 Linux 专用进程信号超时。原包三个空 JS 文件由工作区 general-agent 对应模块补齐，统一换行后按包内 SHA-256 清单验证。没有单独运行针对短粗线蜡烛的 CC 入口。

脚本返回 8 份通过、51 份风险、6 份证据不足。两项静态文字重叠规则分别命中 34 和 31 份。滚动表格边缘、正常浮层和图形识别失败都会影响筛选结果。各规则作为检查线索，按实际可读性或功能扣分，避免同一缺陷反复扣分。脚本风险与最终得分并列展示，不能由二者差异推算误报率。

## 复现

在 RL_rubrics 下按顺序运行，依赖旧看板数据、原子版浏览器回执、同事脚本包、general-agent 和本机模型配置。rules 目录保存模型对照草稿，published 目录保存经过复核的计分规则。合并索引绑定本次冻结的 13 题，题目或原子项发生变化时需复核索引及补充要求。

```powershell
uv run python -X utf8 combine_rules.py
uv run python -X utf8 coverage_rules.py
uv run --with playwright --with pillow --with numpy python -X utf8 screen_local.py
uv run --with playwright --with pillow --with numpy python -X utf8 judge_combined.py
uv run --with playwright python -X utf8 check_selections.py
uv run --with playwright python -X utf8 publish_combined.py
```
