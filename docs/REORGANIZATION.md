# 历史整理方案

目录拆分已实施。当前入口和模块路径见 [README](../README.md)，本页只保留迁移前的规划。


## 接手后先做什么

请等当前测试和写入结果的子进程结束，先保存测试结果，记录对应提交、工作区改动、运行参数和输出目录。若接下来还要在同一份代码上续跑，先在独立分支和工作树完成整理，等续跑结束再合并。新工作树缺少被忽略的本地数据，离线检查可复用原虚拟环境的 Python 绝对路径。

**本轮建议完成第 0～2 步，交付可独立合并的目录整理。** 第 3～4 步涉及正式评测和缓存，另批实施。不要顺手改提示词、规则拆分、模型参数、客观或视觉判分、根因去重、封顶逻辑。保留原始交付、历史报告和缓存所在位置。

勘查基准为 `b971c4c`，当时根目录有 88 个受跟踪的 Python 文件，其中测试 12 个，`experiments/qc/` 递归有 154 个。接手时以实际 HEAD 为准。此前看到未跟踪的 `experiments/qc/FRESH100_RESULTS.md`，请将其作为测试工作的产物单独处理。每批只暂存本批文件，检查暂存差异后单独提交，避免混入其他会话的改动。

## 0. 固定基线

从 `kline-rl-rubrics/` 根目录执行。下面示例适用于 bash 和 zsh。使用已安装依赖和 Chromium 的环境，保留同一个临时目录供迁移后比较。

```sh
baseline=$(mktemp -d)
echo "$baseline"
git rev-parse HEAD > "$baseline/head"
git status --short > "$baseline/status"
git ls-files '*.py' > "$baseline/python-files"
python3 -V
./scripts/test_qc.sh > "$baseline/qc.before" 2>&1
echo "qc exit=$?"
tail -n 12 "$baseline/qc.before"
python3 -m unittest discover -s . -p 'test_*.py' -v > "$baseline/root.before" 2>&1
echo "discovery exit=$?"
tail -n 12 "$baseline/root.before"
```

- 核心回归与根目录测试发现互为补充。记录用例名、数量、失败、错误和跳过原因。缺少交付数据时明确列出受影响的用例。不要因迁移后少发现用例而误报通过。
- 对现有生成和取证 CLI 保存 `--help` 输出。归档入口 `experiments.qc.merge_batch` 先阅读参数处理，避免把帮助参数当归档路径。不要为验证目录调整重跑付费模型、搜索或整批评测。
- 记录 [merge_batch.identity](../experiments/qc/merge_batch.py) 与 [merge_live.version](../experiments/qc/merge_live.py) 的返回值。可以在相同环境下用以下空任务探针检查源码指纹，再用同一份冻结样本验证实际任务身份。空任务检查不包含真实输入。

```sh
KLINE_V28=ABC QC_OUTPUT_LIMIT=20000 python3 - <<'PY' > "$baseline/fingerprint.before"
from pathlib import Path
from experiments.qc import merge_batch, merge_live
print(merge_live.version())
print(merge_batch.identity(Path("."), {}))
PY
```

## 1. 先迁移测试

1. 新建 `tests/__init__.py`，将根目录 12 个 `test_*.py` 用 `git mv` 移到 `tests/`，先保持文件名和测试内容。实验专属测试本轮留在原处。
2. 更新 [scripts/test_qc.sh](../scripts/test_qc.sh) 中三个根级模块名为 `tests.test_atomic_formal`、`tests.test_rubric_atoms`、`tests.test_formal_reward`。保留原有实验用例清单和从任意目录启动的行为。
3. 更新 [run_p0.py](../run_p0.py) 中以字符串传给 unittest 的 `test_p0`，以及测试内部互相导入的模块。特别检查 `experiments/qc/` 下的 `test_general.py`、`test_quality.py`、`test_supplemental.py`。它们会导入 `base`、`audit` 或 `AtomicFormal`，包含函数内部的延迟导入。
4. 搜索旧命令、文档和脚本，区分当前使用说明与历史运行快照。更新有效调用，保留历史记录。不要通过全局修改 `sys.path` 兼容旧导入。
5. 重跑第 0 步的两组测试，额外运行 `python3 -m unittest experiments.qc.test_quality`。比较用例时只消去新增的 `tests.` 前缀。若发现错误，先修复本批再提交。

## 2. 用 trio 验证实验脚本迁移方式

将 `trio_judge.py`、`trio_report.py`、`trio_markdown.py` 移入 `experiments/trio/`，加 `__init__.py`，本轮保留原文件名。静态检查只发现组内和测试导入，移动前仍需检查 shell、文档、字符串调用和仓库外已知启动脚本。

- 组内改用相对导入，测试使用 `experiments.trio.trio_judge` 等完整路径。在 README 写清从仓库根目录通过 `python -m experiments.trio.<模块名>` 启动。若发现仍在使用的外部直接调用，保留对应薄入口或将该文件留到下一批。
- 核对 `BASE`、`HOME` 与旧版解析到同一路径。用 `python3 -m unittest tests.test_trio` 验证，缺少基准数据时记录限制。避免直接执行会启动评测或覆盖报告的模块。
- 重跑核心回归、测试发现及指纹探针，将输出另存为 `*.after`。用 `diff -u "$baseline/fingerprint.before" "$baseline/fingerprint.after"` 确认本轮没有改变批次身份。更新 README 的目录索引，提交本批。

按勘查版本计算，以上两步可将根目录 Python 文件从 88 个减少到 73 个。文件数量只用于核对迁移范围，不能替代功能验收。

## 3. 后续分批整理生产代码

每行可拆成多个独立提交。先迁移位置与导入，保持业务实现，再单独改内部结构。保留根目录的常用生成、评测入口和原命令行参数。长期目标是根目录仅保留少量兼容入口。

| 顺序 | 目标位置 | 迁移对象与约束 |
| --- | --- | --- |
| 3a | `kline_rl/common/` | 先集中仓库根路径、配置与文件读写，再从生成脚本抽出 Services、模型响应解析和搜索调用。保留原导出供现有调用方逐步迁移。 |
| 3b | `kline_rl/generation/` | 生成、原子规则、合并与覆盖。保持提示词和知识文件的加载位置、Reward Map 字段、顺序和 ID。 |
| 3c | `kline_rl/evidence/` | 提取 P0 中仍在用的 Workspace、行情、指标、浏览器和视觉取证。原 workspace 保持只读，补充行情与交付数据继续分开。 |
| 3d | `kline_rl/agent/`、`kline_rl/reporting/` | 分开初判、自查、复审与发布。检查 agent_run 对 p0_agent、agent_harness 对 p0_market、agent_publish 对 loop_categories 的依赖。独立评测不得读入历史判分。 |
| 3e | `kline_rl/scoring/`、`kline_rl/pipeline/` | 整理正式判分与流程编排。逐个迁出 experiments/qc 中实际使用的 delivery、mandatory、general、impact、quality、evidence_review 等能力。保留原归档批量入口。 |
| 3f | `experiments/`、`docs/`、`resources/` | 确认生产调用已解除后，再归组 loop、regress、render、P0 历史流程。最后移动静态资源和说明，检查 Git 跟踪规则及加载路径。 |

**三个需要单独验证的风险**

- [生成脚本](../generate_kline_rubrics_llm.py) 通过 `__file__` 定位根目录。迁移时区分仓库资源路径、上级配置路径和用户传入的相对路径。不要改变用户传入路径相对当前工作目录解析的语义。
- [run_agent.py](../run_agent.py) 的 `stage()` 拼接脚本名并启动子进程。迁移后用明确的模块映射和 `sys.executable -m`，保留工作目录、UTF-8、参数和失败传播。用 mock 验证 `--refresh` 的各阶段命令，无需真实运行整条管线。
- 两处指纹函数会读取具体源文件，且包含自身源码。迁移后应覆盖真正执行的实现文件，不能只哈希兼容入口。若修改实现导致指纹变化，保留旧批次只读，在新目录验证并记录变化原因。禁止硬编码旧指纹、手改缓存标识或直接复用未经核验的旧判分。

## 4. 生产迁移验收与交接

从现有归档选有冻结输入的样本，覆盖客观计算、交互或导出、视觉分档、同因去重与封顶。使用相同的模型响应、证据和配置，在临时输出目录离线重放。缺少可重放样本时先补固定夹具，标注实际覆盖范围。

| 检查项 | 验收条件 |
| --- | --- |
| 生成 | 同份冻结响应得到的规则 ID、顺序、分组、字段和 Reward Map 一致 |
| 评测 | 逐项分值、证据关联、根因分组、原始分、封顶分和最终 Reward 一致，不能仅比较平均分 |
| 入口 | README 的常用命令、参数、默认资源与输出位置保持可用，子进程无旧路径残留 |
| 回归 | 核心回归和受影响用例无新增失败、错误或漏测，既有失败及未验证项单列 |
| 缓存 | 第 1～2 步指纹保持一致，后续生产迁移有可解释的版本记录和隔离验证 |
| 交付 | 仅提交本轮代码、测试和必要说明，记录各批提交号、前后测试结果、未完成项和兼容入口 |

若某批出现新增分差或意外缓存变化，暂停依赖该批的迁移。按该批提交定位问题，需要回退时仅撤销本次整理对应的提交，保留其他会话的成果。不要清空工作区或删除历史批次。
