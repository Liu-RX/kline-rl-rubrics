# RL 批量接入

## 准备评测机

在 macOS 评测机的仓库根目录完成一次安装。Python 3.9 已验证。使用其他虚拟环境时可将 `PYTHON` 指向对应解释器。Chromium 和模型凭据均不随源码发布。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-qc.txt
.venv/bin/python -m playwright install chromium
./evaluate --help
```

- 生成调用 `gemini-3.8-flash`，读取仓库上一级的 `model_config`。默认评测调用 `gemini-4-neon`，使用 high 推理模式，读取同目录的 `gemini_model_config`。两者均按键值行读取 `model_url` 和 `model_key`。可以用 `KLINE_MODEL_CONFIG` 和 `KLINE_GEMINI_MODEL_CONFIG` 分别指定配置文件的绝对路径。使用 `--judge flash` 时两阶段均用 Flash。
- 完整评测需要 macOS Seatbelt 限制模型生成的复算代码。Linux 训练机可将交付批次放在共享存储上，在 macOS 评测机运行命令，取回 JSON。未验证 Linux 原生冷启动。只对可信数据使用批准的模型网关，工作目录内容、图片和 Actor 回复会发送给模型。
- 每份交付使用独立的最终 workspace，包含本轮需要检查的文件。不要放入凭据、日志、轨迹、其他模型交付或人工意见。支持自包含 HTML。浏览器处于离线环境，依赖外网的页面可能无法正确展示。预检拒绝未知远程脚本。若使用已支持的 ECharts 外链，需在评测机上提供 [本地副本](../experiments/qc/chart_runtime.py)。

## 一条命令

创建 UTF-8 的 `rollouts.jsonl`。每行一个对象。下例展示同题两份独立交付。

```jsonl
{"id":"step-12/rollout-1","query":"展示过去一周日K和成交量","answer":"已生成交互图。","workspace":"rollout-1/workspace","html":"index.html"}
{"id":"step-12/rollout-2","query":"展示过去一周日K和成交量","answer":"请打开图表。","workspace":"rollout-2/workspace","html":"chart.html"}
```

`id` 是批内唯一字符串，`query` 是原始题面，`answer` 是 Actor 的最终回复。无回复时显式填空字符串。workspace 可为绝对路径或相对清单的路径，html 相对该 workspace。清单和缓存目录都应位于 workspace 外。冻结输入后再启动。

```sh
./evaluate /data/rollouts.jsonl --cache /data/kline-cache > /data/rewards.json
```

已有 [pages.json 归档](RELEASE_GUIDE.md) 时改用 `./evaluate /data/archive`。归档内复用同一个 q 的规则，缺失时自动生成。JSONL 则按题面和生成代码、规则、模型配置版本，在同一缓存根目录跨批次复用。评测输出与批次输入绑定。已有归档需可写，JSONL 模式不会改动 Actor 工作目录。缓存中含原始交付副本和证据，请限制访问。

## 返回值和异常处理

标准输出是与输入同序的 JSON 数组。每行结果包含原始 id、归一化 reward、policy、各等级的根因数 counts、门槛失败标记 gate_failed、不可用的专项列表 unavailable，以及评测机上的完整报告路径 report。B 计分下，1 个 S1、1 个 S2 对应 0.89。不要再除以 100。各策略详见 [计分协议](../REWARD.md)。

```python
import json
import subprocess

proc = subprocess.run(
    ["/path/to/kline-rl-rubrics/evaluate", "/data/rollouts.jsonl"],
    check=True, stdout=subprocess.PIPE, text=True,
)
rows = json.loads(proc.stdout)
rewards = {r["id"]: r["reward"] for r in rows}
```

- 进度与诊断写入 stderr。非零退出时不要发放该批 Reward。保持输入、参数和代码不变重试，可复用已完成阶段。成功时批次目录同时保存 rewards.json。
- 训练前核查 unavailable。个别探针可能因页面实现不适用或取证失败而不可用，仍返回已有证据的评分。若训练要求对应证据，应单独隔离这类样本。设 `QC_STRICT_EXTRA=1` 可让专项异常抛出，但不能让不适用的页面变得可测。
- 默认每个批次上限为 32 路模型评测请求、4 路短期浏览器取证和独立常驻 Agent 浏览器。可调整 `QC_MODEL_SLOTS`、`QC_BROWSER_SLOTS`，生成阶段另用 `QC_GENERATE_WORKERS`，默认 20。多批并跑时预算叠加。
- 默认独立复核。保护版联合复核仅在设置 `QC_COMBINE_ROOTS=1` 时启用。更换计分策略可用 `--policy A` 等参数，可能触发新的批次。仅比较计分时使用离线账本重算。

### 专项异常重试

结果的 `errors` 记录发生异常的专项及异常类型。训练调度器应先隔离这些结果。用相同参数追加 `--retry-errors` 可以复用初判、终判及专项 B/C 的证据，只重跑发生专项异常的产物的独立复核。旧报告和旧汇总保存在批次内的 `reviewed/retries/`。重试需要模型配额，完成后再次检查 errors。没有足够定位点等正常采样限制只列入 unavailable，不会因该选项重跑。需要专项检查完整覆盖时，在训练端额外筛选 unavailable 为空的行。
