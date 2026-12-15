# 金融 harness 的 K 线两级评测

先固定 query 对应的 rubrics 和 reward map。现有评测管线完整取证并打分。第二阶段读取同一份评分回执，仅向浏览器 agent 派发仍影响分数或 reward 定稿的 unknown 的视觉或交互条目。数字、历史来源和交付门槛等证据缺口按原类型保留。以后仅在回归中确认有用户要求或适用质检规则未被表达时，才修改 rubrics。本轮调试固定 4.17 的条目和权重。

## 补评如何执行

1. 一次补评含一份产物、一个条目和对应锚点。视觉模型先看默认截图及只读的控件状态，再自行选择点击、滚轮、拖拽、悬停、重置、切换视口或打开同份产物中的其他已交付 HTML。每次动作自动产生真实截图、动作坐标、可见文字和控件状态。网页在 39 上现有 finance harness 镜像的独立 Chromium 容器中运行，以只读方式挂载该产物目录。浏览器容器使用离线网络模式。
2. 默认每条最多 7 次行动模型调用，裁决最多使用 5 张已绑定的截图。另一个独立请求对同一条 rubric 和引用证据给结论，既有评分回执和行动模型的判档不进入这个复核请求。两次判档一致且证据通过程序检查才合并。鼠标动作无法产生可观测变化、缺对应视口或引用不存在的截图时继续待核。视觉通过如涉及窄屏悬停，需要两处实际悬停。模型判通过时，如有明确浮窗遮挡或同一截图有多处强几何冲突，也继续待核。
3. 补评只能更新该产物的指定 unknown 项。原打分器重新计算区间、封顶及 reward，旧回执单独保留。独立复核提示严重错误时保留原待核项，回到对应扣分门槛复查，避免普通补评隐式加减训练封顶。
4. 回执逐条记录两次模型判定、各动作和截图指纹、原 judgement 指纹、模型调用和前后分数。浏览器未启动、网关超时或证据冲突都保留为可定位状态。

第二阶段是使用现有容器、Chromium 和受限工具的专用 agent 循环。生产生成入口仍为现有 Claude Code 后端。补评模型沿用本轮已连通的 OpenAI 兼容接口，默认使用 Gemini 3.8 Flash 的截图能力。Serper 调用为零。

## 39 上运行

入口位于 `/data1/l00947525/finance-harness/deployment/kline-evaluation`。运行目录放在 harness 的 `runs` 下。运行目录至少有 `dataset/index.json` 和 `dataset/queries/` 等原评测输入、`rubrics/rubrics.json`、`rubrics/reward_map.json`。模型配置使用私有文件。Chromium 使用既有 ARM64 库和 CJK 字体；可用现有 finance harness 镜像安装 ARM64 的 Playwright 1.66.0 与 CPython 3.11 的 greenlet 3.3.2 到 harness 的 browser/python-packages 目录。也可使用本次运行的 packages 目录或通过 KLINE_EVAL_PACKAGES 指定。

```bash
bash /data1/l00947525/finance-harness/deployment/kline-evaluation/run_evaluation.sh \
  /path/to/private/run /path/to/private/model.conf all
```

可指定 `collect`、`score` 或 `follow-up` 运行单阶段。补评默认输出至新的 `stage2`，避免覆盖取证回执。要重试指定条目，可对现有 stage1 分数新开输出目录，用 `follow_up.py --only RUN_ID` 选择产物。

历史网页取数可追溯性要求生产端保留请求与响应。遇到仅能操作 UI、无法核对具体冻结行情字段的要求，优先给浏览器 agent 增加按标的、日期、字段查询的只读冻结证据工具，并继续用同源校验约束判分。
