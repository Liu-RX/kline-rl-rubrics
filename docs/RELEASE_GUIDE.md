# 使用与复现

新接入请先读 [RL 批量接入](RL.md)。运行 `./evaluate /data/archive` 即可补齐规则并用 Neon High 评测。下文保留 RC1 底层命令，直接调用 merge_batch 时默认使用 Flash。

## 入口选择

|任务|入口|需要的输入|
|---|---|---|
|无密钥回归|[scripts/test_qc.sh](../scripts/test_qc.sh)|已安装依赖及 Chromium|
|生成规则|[generate_kline_rubrics_llm.py](../generate_kline_rubrics_llm.py)|题面文件、模型网关|
|已有归档批评测|[merge_batch.py](../experiments/qc/merge_batch.py)|交付、题面、编译后的规则、模型网关|
|复审已有初判|[run_agent.py](../run_agent.py) 的 --standalone --archive|已有初判和自查的可信归档|
|只比较分数|[reward_schemes.py](../kline/scoring/reward_schemes.py)|带 ledger 的正式原子账本|
|重放专门实验|[trio.sh](../experiments/qc/trio.sh)|固定目录、双批实验清单、私有数据及对应模型配置|

在仓库根目录按 [README](../README.md) 安装环境。命令行帮助和核心回归无需凭据。生成及在线评测会发送交付材料给配置的模型服务，只在获准环境使用。模型配置和包含证据的输出放在版本库外。部分自主代码复算依赖 macOS 沙箱，其他系统须验证支持范围。

## 归档批评测

仓库上一级 model_config 文件使用 model_url 和 model_key 两个键，每行一个键值对。通用批入口默认使用 gemini-3.8-flash。双批实验在独立配置下使用 Flash 生成及 Neon High 评测。更换入口前确认实际模型，不要把两套运行结果混作同一基线。

归档根目录包含 pages.json 和 rules。pages.json 的每个键标识一份交付，q 是题目键，均用字母数字。同题多份交付共享一个 q。示例中的路径替换为本机绝对路径。

```json
{"r01":{"q":"q01","query":"绘制日K线并展示成交量","path":"/data/r01/files/workspace/index.html","delivery":"/data/r01/delivery.json"}}
```

delivery.json 包含相同的 query、最终回复 answer 和 files。files 将相对 files 目录的文件名映射到 SHA-256，例如 workspace/index.html。只有 HTML 时使用 html 子目录，不能据此推断其他附件缺失。使用可信归档，避免混入轨迹、凭据或历史判罚。

rules/q01.json 需要完整编译结果，包含 query、agentSpec、reward 和 office。公开生成 CLI 的展示文件不能直接当作批评测规则。可用以下命令为新归档生成批评测所需的规则，已有规则时先确认题面与版本。生成会调用模型。

```sh
export ARCHIVE=/data/archive
python - <<'PY'
from pathlib import Path
import os
from experiments.qc import eight_run as pipeline
from atomic import read
pipeline.OUT = Path(os.environ['ARCHIVE']).resolve()
queries = {}
for p in read(pipeline.OUT/'pages.json').values():
    q = p['q']
    if not q.isalnum() or queries.setdefault(q,p['query']) != p['query']:
        raise ValueError('invalid query key')
for job in queries.items():
    pipeline.generate(job)
PY
KLINE_V28=ABC KLINE_REWARD_POLICY=B python -m experiments.qc.merge_batch "$ARCHIVE"
```

批处理打印归档下的 batches 子目录。取 reviewed/results 中的最终结果，核查 score、rewardPolicy、rewardCounts、ledger、rootSymptoms 及 stateReview。未取得证据的状态不可当作验证通过。需要严格报错时使用 QC_STRICT_EXTRA=1。

## 实验与回退

- KLINE_EXTRA_QC 默认 all，也支持 goals、visual 和 off。KLINE_ROW_QC 支持 all、split 和 off，默认跟随完整补查。仅做原版对照时显式指定 off。
- KLINE_V28=ABC 启用完整扩展。计分与低成本重算见 [REWARD.md](../REWARD.md)。复核步骤见 [STATE_REVIEW.md](../experiments/qc/STATE_REVIEW.md)。
- Git 标签 v1.0.0-rc.1 固定发布源码。需要复现前一主分支时可在另一目录执行 `git worktree add --detach ../kline-before-rc ec39c90`。运行缓存分开保存。
