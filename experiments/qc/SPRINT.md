# 三份交付的视觉复判

从已有 Neon 评测中选取两份带人工问题的交付与一份通过对照。冻结原客观判分、题面和取证历史。Neon 在本次复判中超时，完整对照使用 gemini-3.8-flash。仅重跑视觉裁决，不估计端到端通过率。每组每份取一次成功结果。样本为定向选择，不估算总体误报率。

| 模式 | 视觉规则 | 给模型的证据 |
| --- | --- | --- |
| original | 旧规则 | 首张和末四张 |
| split | 按需拆分，保留题面专属项 | 同上 |
| coverage | 同 split | 先回收旧截图，再补齐缺失状态 |
| focus | 同 split，补充光标与临时浮窗豁免说明 | 同 coverage，并将浏览器测量结果绑到对应截图 |
| compact | 原规则加同样的豁免说明 | 同 focus |

中科曙光、太阳纸业和 MarketAxess 分别从 5 张扩充至 12、9、7 张。后三组每份截图逐字节相同。操作有截图不保证触发预期变化。拆分后视觉块仍占原总权重，新项均分块内权重，单个缺陷对总分的影响可能减弱。focus 同时引入坐标与提示调整，不能单独归因。

按人工问题逐项核对扣分对象、触发状态和表现。太阳纸业窄屏复位不算缩放；中科曙光正常悬停遮住辅助线不算原标注冲突。最高点图钉轻触区间高末字的 E27 存疑，按严格口径排除。人工标注只在复核与看板阶段读取。

## 本地复现

依赖本地存档、Playwright、网关配置。下列命令复用已有结果，输出位于 evaluation/v2/qc/full/sprint-flash。

```sh
for mode in original split coverage focus compact; do
  .venv/bin/python -m experiments.qc.sprint "$mode" h03 n11 h17 --flash
done
.venv/bin/python -m experiments.qc.sprint_report h03 n11 h17 --flash
.venv/bin/python -m unittest experiments.qc.test_visual_pass
```

## 结果

严格命中依次为 0、0、1、2、1 项，分母均为 9。focus 命中滑块左端日期裁切和缩放后价格框覆盖刻度。4 条视觉扣分中另有 1 条存疑和 1 条窄屏复位遮挡被错归题面专属项。通过对照只在 coverage 被扣分。compact 的两份问题样本总分与原规则复判相同，命中对象已经变化。

暂保留为可选实验。优先保留证据回收与按帧定位，继续测试边界与轴刻度的独立裁决。题面专属项仍重复承接通用遮挡，尚不宜直接作为默认奖励。
