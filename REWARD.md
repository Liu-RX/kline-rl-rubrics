# 正式原子评测计分

`run_agent.py --standalone` 和正式批处理的原子账本默认使用 B。可通过 `--reward-policy A` 选择其他方案，批处理使用环境变量 `KLINE_REWARD_POLICY`。命令行优先。旧的非原子调试模式没有根因账本，不能用此开关。

| 方案 | 百分制计算 |
|---|---|
| A | 原始分按已确认专项封顶，S0 最高 50，S1 最高 80 |
| B（默认） | 100 − 20 × S0 − 10 × S1 − 1 × S2 |
| C | 原始分，保留原子权重、视觉预算和根因去重 |
| D | 原始分 − 20 × S0 − 5 × S1 |

所有方案均保留门槛失败归零，下限为 0。先按根因选择实际扣分行，再取同组最严重的已判等级，包含已确认专项。同一组只扣一次。公式不读取人工标注、盲审或事后复核。

- `score` 是正式 Reward，取值 0 至 1。`rewardPolicy` 标识选用方案，`rewardScores` 同时保存四个 0 至 1 的得分。
- `rewardCounts` 记录扣分根因数量。`fixedPenalties` 以实际扣分行 ID 为键，给出 B 的逐项百分制名义扣分，归零门槛和最低分限制另计。
- `policy` 沿用原子裁决版本名，`ledger[].points` 仍是原始加权损失，供证据归并和历史回放使用。`cap` 只影响 A，不能再对 `score` 二次封顶。`uncapped` 是门槛归零前的原始分。

切换方案无需重跑模型。已有结果不会自动覆盖，可用以下命令将原子账本文件或目录另存到新目录。
```sh
.venv/bin/python -m kline.scoring.reward_schemes path/to/reviewed/results path/to/new_results --reward-policy B
```
