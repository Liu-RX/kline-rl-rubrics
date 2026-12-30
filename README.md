# K 线 Rubrics 与 RL 评测

用一个批次的用户问题、最终工作目录和 Actor 回复生成原子 Rubric，运行浏览器取证、金融复算与独立复核。训练端按原始 ID 读取 0–1 的 Reward。

## 一键评测

完整在线评测目前在 macOS 上运行。代码复算使用 Seatbelt 沙箱。首次运行按 [RL 接入指南](docs/RL.md) 安装依赖并配置模型网关。准备好 JSONL 后执行

```sh
./evaluate /data/rollouts.jsonl > rewards.json
```

已有包含 `pages.json` 的交付归档时，直接传归档目录。两种模式均支持自动补齐规则、断点恢复、按根因计分。标准输出只写 JSON，进度和诊断写入标准错误。

| 参数 | 默认行为 |
|---|---|
| `--judge neon` | Flash 生成规则，Neon High 评测。也可指定 `--judge flash` |
| `--policy B` | S0、S1、S2 每个独立根因分别扣 20、10、1 分，门槛失败归零。支持 [A/B/C/D](REWARD.md) |
| `--cache DIR` | JSONL 模式默认使用输入文件旁的 `.kline-cache`，同题跨批次复用冻结规则 |

## 代码导航

| 路径 | 用途 |
|---|---|
| [evaluate](evaluate) · [kline](kline/__main__.py) | RL 命令、输入校验、结果导出 |
| [generation](kline/generation) · [resources](resources) | 规则生成、原子化、金融知识和提示词 |
| [agent](kline/agent) | 多轮自主取证、工具与自查 |
| [scoring](kline/scoring) | 金融计算、判罚、根因归并和 Reward |
| [experiments/qc](experiments/qc) | 现役浏览器探针、复核及批量调度实现，亦含实验脚本 |
| [tests](tests) · [scripts/test_qc.sh](scripts/test_qc.sh) | 核心测试和历史回放 |
| [legacy](kline/legacy) · [examples](examples) | 历史评测及共享组件、早期固定样例 |

根目录保留五个旧命令的兼容入口。新代码使用包路径导入。运行核心测试可执行 `PYTHON=.venv/bin/python sh scripts/test_qc.sh`。

[20 份验收记录](docs/RL_REGRESSION.md) · [归档格式](docs/RELEASE_GUIDE.md) · [效率实验](docs/PERFORMANCE.md) · [历史流程](docs/HISTORICAL.md) · [双批实验](experiments/qc/TRIO_RESULTS.md) · [人工意见复核](experiments/qc/TRIO_DIAGNOSIS.md) · [版本记录](CHANGELOG.md)
