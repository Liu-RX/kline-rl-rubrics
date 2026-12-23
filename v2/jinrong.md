# jinrong 真实交付试验

## 样本和隔离

本地输出在 evaluation/v2/jinrong，目录权限 0700，原始数据、模型缓存、逐项结果及看板均不提交。远端只读。导入依赖上级目录的 K线单页候选.csv 和 jinrong SSH 别名。筛选 finance_kline261112 批次中题面预览含交易日、前复权、K 线和交互提示的单页样本。每类按题面哈希取前十个候选，排除重复题、最终答复未点名网页等情况，每类取六个。哈希只能排除文本完全相同的题。首轮产生的额外候选留在本地缓存，不在评分清单中。

开发组、预留组各三份人工八项通过和三份含失败。private 中放轨迹、清单、人工标签与原文件，blind 中放网页、已脱敏最终答复、事件元数据和抽取的数值。模型看不到人工评分及备注。仅发送题面、交付内容、所需证据片段和截图，网关为明文 HTTP，迁移批次前需再核验数据与网络条件。代码对最终答复做路径、链接清理和基础敏感信息阻断，这不保证任意新样本都满足脱敏要求。

只对清单哈希和题面哈希一致的输入开评。assets 按 HTML 引用加载同目录白名单 JS、CSS 或图片并核对哈希。market_input 支持部分日线 CSV、OHLC JSON 以及标的匹配的 qfqday 格式，对显式手、万手或股单位归一，未标明的量留空。当前得到 10/12 份工作目录底稿。它们可验证内部一致性，不能证明行情来源可信或交易日历准确。provenance 只保留匹配到工具调用的返回中可识别的首行数值片段和事件序号，不向模型传整条命令或原始轨迹。不能据此证明全序列同源。

## 新一轮运行

先按 README 安装 Playwright、Chromium 和 agent-browser。下列命令在仓库根运行，建议使用新的实验目录留存旧结果。jinrong 和 pilot_report 当前约定使用 evaluation/v2/jinrong 及 next 目录，重复运行前另存整个试验目录。每次调用模型都会消耗配额。

```sh
D=evaluation/v2/jinrong
P=.venv/bin/python
$P -m v2.jinrong
$P -m v2.market_input
$P -m v2.provenance
$P -m v2.assets
$P -m v2.generate --models gemini-3.8-flash --input "$D/queries.json" --out "$D/next/drafts"
$P -m v2.review "$D/next/drafts/gemini-3.8-flash" --out "$D/next/review"
$P -m v2.finalize "$D/next/review" "$D/next/final"
$P -m v2.pilot next dev --attempt complete
$P -m v2.pilot next holdout --attempt complete
$P -m v2.visual_probe
$P -m v2.pilot_report
```

每个主评最多 6 轮调查加一次提交。复核可使用单独的 --attempt 文件夹。visual_probe 可以直接重跑补齐失败回执，观察缓存不变。它使用独立上下文和预设的五张截图，专门诊断视觉，不干预主 Judge 的自由探索。主评和专项均不能用来替代对方。报告只在最后对照人工字段；通过点击截图检查证据。checked 文件为校验后的结果，原始 decision 保持不变。

## 实验边界

第一轮开发集 6 份在无行情、工具错误引用和模型输出异常下均没有可用的整份判分。调整后，12 份均有逐项回执。主评先以 HTML 和底稿运行，再补入原始答复和必要依赖。后续回执处理、坐标越界与收益端点检查应用于已保存证据，未强制重复所有模型调用。分析背景与投资建议的最后一次提示词修改未用于重新生成这 12 份冻结规则。辅助视觉结果在审阅初轮判分后才运行。预留组在排查环境问题时已使用，不能当作独立泛化测试；也不能由平衡抽样估计生产失败率。

视觉专项发现人工问题页 4/6，另在人工通过页中提示 2/6。八项分别对照，人工共 16 个失败字段，专项共报 11 个，交集仅 4 个。部分原因包括滚动截图边缘、控件是否命中、视口和判据差异。不得将整页问题命中解释为发现相同缺陷。专项不直接发奖。适合下一步用同一视口和操作序列复核双方分歧。
