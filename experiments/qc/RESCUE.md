# 严重问题补查回测

从 sealed50 和 blind50 定向选取 26 份单文件交付。19 份有 21 条既有独立严重问题，另 5 份曾未获得计算结果，2 份曾出现计算误判。两批历史评分版本有差异。A 直接沿用历史评分与既有复核记录。本实验不改正式奖励，不能外推新样本召回率或误报率。

| 方案 | 单独命中 | 加到 A 后覆盖 | 新找回 |
| --- | ---: | ---: | ---: |
| A 历史实扣 | 13 | 13 | — |
| B 主图差分、多点悬停、两种拖动、缩放平移 | 8 | 17 | 4 |
| B2 增加全视口、调整提示和差分过滤 | 6 | 15 | 2 |
| C 自主 Python 复算与浏览器操作 | 5 | 15 | 2 |
| B 与 C 取并集 | 12 | 18 | 5 |

B、B2、C 分别给出 21、19、26 条候选。按具体问题对齐，取并集是假设复核能选出正确候选的上限。未匹配的候选包含新问题、重复问题和误报。未做穷尽标注。B2 与 B 同时改变了多个因素，单轮结果无法归因于图片尺寸。C 脚本均有输出，2 份有浏览器操作超时。C 对福斯特报错日期、对东兴证券未报遮挡量柱，均未算命中。

## 复现

在仓库根目录使用已安装 Chromium、Playwright、NumPy、Pillow 的项目环境。依赖本地归档、原始产物与模型网关。C 需要 macOS Seatbelt，仅在隔离测试机运行。每个脚本有 CPU、输出和超时限制，无独立内存配额。C 浏览器操作由有限动作列表代执行。已有判词会跳过，重新实验需先另存输出目录。首轮 B 的差分过滤未排除孤立十字线，当前脚本已更新，重新生成会有差异。

```sh
export QC_OUTPUT_LIMIT=18000
python -m experiments.qc.rescue capture --flash
python -m experiments.qc.rescue B --flash
python -m experiments.qc.rescue capture --flash --context
python -m experiments.qc.rescue B --flash --context
python -m experiments.qc.rescue_code --flash
# 完成独立审核后，在输出目录写入 alignment.json
python -m experiments.qc.rescue_report --flash
```

归档对齐表 rescue_flash_alignment.json 仅适用于本次判词。键为产物、组、从 1 开始的目标序号，值为该组从 1 开始的候选序号。重跑后应重新核对。生成与取证均不读取该表。
