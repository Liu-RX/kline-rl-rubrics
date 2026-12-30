# 历史流程与固定调试集

以下内容用于回看早期实验，当前接口和计分以文首链接为准。

### 早期固定调试集与基线

固定调试集包含 13 道题，每题 5 份交付。用 [debug_set.json](../examples/debug_set.json) 查原题、run_id、交付文件和页面。按 run_id 关联取证记录与判分结果。

### 生产规则

[生成流程](kline_rl_workflow.md) · [提示词](../resources/kline_rubric_prompts.json) · [领域知识](../resources/kline_rubric_knowledge.json) · [校准记录](kline_rl_calibration.md)

从仓库根目录执行。下面用 PowerShell 提取第一题，第二步会调用模型，默认读取上级目录的 LLM_serper_config。

```powershell
$cases = Get-Content examples/debug_set.json -Raw -Encoding UTF8 | ConvertFrom-Json
[IO.File]::WriteAllText("$PWD/kline_extra_K02.txt", $cases[0].query)
python generate_kline_rubrics_llm.py kline_extra_K02.txt --output sample.json --reward-map sample_map.json --trace sample_trace.json
```

检查生成条目是否覆盖题面，并按[质检回放](../evaluation/qc_audit/report.md)核对可验证性。固定集评测读取下表的基准规则，p0_agent.py 的 spec 函数再补充行情一致性等检查。上述示例输出不会自动替换基准。

### 评测与复核

准备 Python、Playwright 和 Chromium。模型配置 1214_model_api_config 放在仓库上级目录。按 [screen_local.py](../kline/legacy/screen_local.py) 的 DATA 路径挂载同级 1209-SFTcheckpoint-rollout 数据，保留 tasks/<run_id>/workspace 目录结构。原始交付、密钥、截图和完整运行缓存由本地保管，克隆后无法直接重放全部结果。

| 命令 | 用途 |
| --- | --- |
| `python run_agent.py --standalone --refresh` | 从本地输入重建行情、浏览器证据及指标，独立判分 |
| `python run_agent.py --standalone` | 复用已有证据，初判和自查后写入 evaluation/agent/standalone |
| `python run_agent.py` | 调试复审，需备齐历史反证与反馈，生成报告 |
| `python run_agent.py --held` | 额外评测 25 份留出产物，规则在 evaluation/loop/rules |

早期基线的客观项取 0 或 1，视觉项结合截图取 0、0.5 或 1，总分为逐项平均。排查时先看[工作目录取证](../evaluation/p0/report.md)，再看[评测报告](../evaluation/agent/report.md)和[三模型盲评对照](../evaluation/trio/report.md)。看板的动态数据需要本地生成。

### 固定调试集

点击题号查看对应基准规则。各题运行编号从 __r01 到 __r05。

| 题号 | 标的 | 代码 | 产物数 |
| --- | --- | --- | --- |
| [kline_extra_K02](../evaluation/qc_audit/spec/kline_extra_K02.json) | 南山铝业 | 600219.SH | 5 |
| [kline_02](../evaluation/qc_audit/spec/kline_02.json) | 微软 | MSFT | 5 |
| [kline_04](../evaluation/qc_audit/spec/kline_04.json) | 英伟达 | NVDA | 5 |
| [kline_05](../evaluation/qc_audit/spec/kline_05.json) | 沃尔玛 | WMT | 5 |
| [kline_07](../evaluation/qc_audit/spec/kline_07.json) | 耐克 | NKE | 5 |
| [kline_08](../evaluation/qc_audit/spec/kline_08.json) | 亚马逊 | AMZN | 5 |
| [kline_09](../evaluation/qc_audit/spec/kline_09.json) | 特斯拉 | TSLA | 5 |
| [kline_extra_K01](../evaluation/qc_audit/spec/kline_extra_K01.json) | 儒意电影 | 002739.SZ | 5 |
| [kline_extra_K03](../evaluation/qc_audit/spec/kline_extra_K03.json) | 中国通号 | 688009.SH | 5 |
| [kline_extra_K04](../evaluation/qc_audit/spec/kline_extra_K04.json) | NextEra Energy | NEE | 5 |
| [kline_extra_K08](../evaluation/qc_audit/spec/kline_extra_K08.json) | 君正集团 | 601216.SH | 5 |
| [kline_extra_K09](../evaluation/qc_audit/spec/kline_extra_K09.json) | 烽火通信 | 600498.SH | 5 |
| [kline_extra_K10](../evaluation/qc_audit/spec/kline_extra_K10.json) | 广合科技 | 001389.SZ | 5 |

### 已归档的规则与判分

- **固定调试集**使用 [13 套实际规则](../evaluation/agent/rules)。按 run_id 查 [独立判分](../evaluation/agent/standalone) 和 [复审终判](../evaluation/agent/published)，各 65 份。上表链接为加工前的基准规则，实际判分请用本段的规则。
- **三模型盲评**见 [逐项对照 CSV](../evaluation/trio/comparison.csv) 和 [汇总 JSON](../evaluation/trio/summary.json)。按产物和编号定位 2,325 条记录中的每一项，对比 Gemini、Qwen、DeepSeek 的分数、理由和参照判分。
- **留出集**见 [5 套规则](../evaluation/loop/rules) 和 [25 份结果](../evaluation/loop/published)。克隆后可在浏览器打开 agent、loop 和 trio 各自的 dashboard/index.html 查看数据，原始交付和取证截图需本地补齐。
- **早期生产批次**见 [全量规则](../examples/kline_rl_rubrics.json)、[奖励映射](../examples/kline_rl_reward_map.json)、[模型试产](../examples/kline_rl_llm_pilot.json) 和 [分数表](../evaluation/kline_rl_rollout_scores.csv)。另存有 [开发批次](../evaluation/dev_final_rubrics.json) 与 [历史留出批次](../evaluation/holdout_rubrics.json)。历史留出批次的 [首轮结果](../evaluation/holdout_scores) 中 kline_05 失败，见 [补跑结果](../evaluation/holdout_parallel_scores/kline_05.json)。历史批次与当前调试集划分不同。
