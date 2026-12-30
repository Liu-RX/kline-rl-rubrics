# V1 规则与 Rollcraft 单份验收

## 代码取舍

V1 的生成入口 [generate_kline_rubrics_llm.py](../generate_kline_rubrics_llm.py) 已经做需求分解、参考卡选择、适用项补齐、范围检查和精度要求校验。V1 的 [agent_run.py](../kline/agent/agent_run.py) 和 [agent_harness.py](../kline/agent/agent_harness.py) 支持自主多轮取证、浏览器操作、逐项证据与三档视觉评分。旧调试实现还依赖冻结结果与历史质检记录。面向单份交付时只用题面、冻结判据、最终交付和答复，不使用其他候选、历史分数和 actor 轨迹。上一轮试验结论见 [三题对照](../v2/trial3.md)。

| 能力 | 保留内容 | 边界 |
|---|---|---|
| 五维专家体系 | 用 F 数据、B 口径、K 金融理解、M 计算、V 视觉交付做生成覆盖审计与结果分类 | 同题冻结规则，一项一个主维度。不能为凑齐维度添加题外要求。当前首测直接加载 V1 规则，由评审标维度，用于调试。生产应提前冻结映射 |
| 行情复算和逐日对账 | 从同一工作区提取行情，按日期、标的、单位和复权基准对齐。复用 [series](../v2/series.py)、[ledger](../v2/ledger.py)、[panel_checks](../v2/panel_checks.py) 中可移植的计算 | V1 的 p0_market.prepare 使用同题投票补值，不能直接用于独立 rollout。缺基准时只能证明内部自洽，根因相同不重复扣。当前首测提供标准化表，由 Pi 写程序复算，尚未接入全部专项 |
| 浏览器 | 原生 browser_inspect 检查页面文本、错误、全页截图。需要保持状态时在镜像内使用 Playwright。agent-browser 复用 CDP 会话看语义快照、元素引用和差异 | 原生工具按次新开 Chromium，页面须在 /app，截图写在页面旁。无法跨调用保留焦点或缩放。Canvas 实际读数以像素和状态为准。无需用每种工具重复走同一路径 |
| 独立多轮取证 | 允许评审自己选择动作、写复算代码、追加或重试 | 不启动固定的多角色接力，不让最终判分弃权。证据不足标低信心。无产物、网关报错或输出不合法属于评测失败 |
| 交互覆盖 | 题面要求、实际暴露的控件和图表手势共同形成入口清单。切换状态再发现控件。每条入口记录动作与前后证据，包含失败 | 同一功能多入口分别测，只按既有规则计分。避免把操作成功视作业务成功。当前由模型清点并登记，宿主做结构校验，仍需对照可见入口和执行记录检查遗漏 |

不迁移 V2 中固定初稿、审查、定稿和多轮专项串行调用的整套流程，暂不引入新权重、门控或跨候选归一。原脚本保留作对照。证据引用、无空分、只读原件和版本记录属于验收约束。

## 单份任务

在 kline-rl-rubrics 根目录运行。使用单独目录，不能在原产物目录内生成任务。prepare 过滤隐藏文件、会话和用户档案，原始工具文件只提取行情表。提交前检查可发送的内容，敏感数据不得传至模型网关。

```sh
P=.venv/bin/python
D=../pangu_stage2_kline_delivery_20261208
$P -m rollout.prepare "$D/tasks/kline_05__r01/workspace" "$D/queries/kline_05.txt" evaluation/p0/spec/kline_05.json evaluation/v2/rc1
rsync -az evaluation/v2/rc1 ali-codex:lrx/finance/
ssh ali-codex 'cd ~/lrx/finance && host/bin/rollcraft validate rc1/spec.json'
$P -m rollout.remote rc1
```

远端目录位于 ~/lrx/finance，使用 host/bin/rollcraft、rollcraft 源码、build 离线预取依赖、runs 试验目录。入口 remote.py 在本机只转发一个模型的 Chat Completions，经 SSH 回环地址临时授权，远端 job.log 为当前调试输出。主模型实际凭据不复制。评审无外网，启用 native_vision 以直接读取截图。该配置用于评测，不作为纯文本训练轨迹。

用 Python -m rollout.check 指定原 case 目录及运行产生的 workspace，核对原始文件摘要、判据数量、合法分值、截图和操作记录格式。不会自动证明引用和判词一致。结果仅可用于单份联调，不能用于估计全量准确度。

## 本次环境

- Rollcraft main 快照 0988aefc86fa4bd7b5760e5030ccf0a12579ef99。服务端为 Git archive 导出的代码，无 GitHub 登录信息。host 使用 Python 3.12、Harbor 0.26.0，按 uv.lock 导出依赖并校验哈希安装。Docker 29.1.3、Compose 2.40.3。
- 官方 Playwright 镜像锁定的 linux/amd64 清单为 sha256:f48dffadeef431c469ddb4d3325abaa084a855cc2ef7c89c9c44537acca23a2b。实际 Pi 镜像 ID 为 sha256:84c210e8aca8e379086cb8d5178c3d1b7ae0dbadd552e7480c77e40678cbf137。服务器 pin.json 保留记录。为适应下载速度，分段下载校验 OCI 层后本地导入，构建时复用预取依赖。使用本目录 Dockerfile.pi，保留原生 actor.py、Pi 0.85.1、pi-mcp-adapter 2.34.0、Node 24.22.1 和 Playwright 1.55.0，增加 Noto CJK 与 agent-browser 0.45.1。不是上游原封不动的镜像。
- Rollcraft 原生 MCP 在 components.browser 开启后提供 browser_inspect。smoke.py 在无网容器中通过 stdio 调用原生工具，再用 Playwright 持续会话执行悬停和缩放，agent-browser 连接同一 CDP 获取交互快照。调试截图在远端 smoke-aoUTMQ。原生工具和交互会话的截图不能混作连续动作。
- Pi 的模型适配在本地 remote.py 完成。合并两种输出上限，Qwen 的 developer 消息按 system 发送，关闭 thinking 并移除有冲突的 reasoning_effort。Rollcraft 中 wire 记录的是兼容转换前的请求。此路径验证调试用途，不能将这些请求直接作为训练验收样本。

## 实测回执

远端 ~/lrx/finance/runs/20261223-230559-finance-judge-3df556，任务包 rc2。本地 evaluation/v2/rc2/actual/report.html。采用 Pi + qwen4-max 对已有的沃尔玛 R01 交付独立验收，不让 actor 重做题，未启动金融批次。下次准备任务时可显式传 --image 加上述完整 sha256 ID 以固定镜像。上述 rc1 为初始任务名，最终试验 rc2 在准备时用了固定镜像 ID。运行前需在远端目录下有相应任务包并具备 Docker 访问权限。

前几次请求出现协议错误，修复后第一次长取证耗尽 36 次预算，保留所有 attempt。最后一次在初始提示中要求优先写出完整判分，并在本地转发时从第 10 次请求开始提醒、第 16 次要求交卷。这个提醒在 Rollcraft 原始请求记录之外。评测成功运行使用 17 次模型请求，均返回 HTTP 200。工具记录有 13 次 bash、6 次 read、1 次原生 MCP、1 次 write。agent-browser 在独立的镜像预检中通过，实际打分时评审使用原生工具和 Playwright。

31 项得 30 分。26 项客观均通过，视觉依次 0.5、1、0.5、1、1，与独立复核初轮截图的意见相符。对 12 条登记记录拆分，包含打开页面、窄屏加载和非 UI 数据复算，不能当成 12 个独立功能。第 31 项引用的右缘截图存在，模型 read 记录里看过普通悬停截图，未发现专门读取该右缘文件的记录，另由 Codex 看图确认右缘浮窗完整。所有原始输入摘要通过。单样本无法验证测评准确率或同题区分度。

本地查看或重建：

```sh
.venv/bin/python -m rollout.check evaluation/v2/rc2 evaluation/v2/rc2/actual
.venv/bin/python -m rollout.report evaluation/v2/rc2 evaluation/v2/rc2/actual
```

## 五题配对试验

固定五题、每题前五份交付。在本地仓库根目录使用项目虚拟环境。试验目录是忽略提交的 evaluation/v2/five。历史 A 取 evaluation/agent/standalone，核对条款与 evaluation/p0/spec 逐字相同。没有把旧分数传入评审。B 换成 Rollcraft，C 增加同一交付的预计算，D 追加交互路径要求，E 保留前三项变动且使用五维目录和核验说明。只有相邻的 B/C、C/D、D/E 是单条件对照。首次冻结依次执行以下命令。

```bash
python -m rollout.expert
python -m rollout.scope
for a in B C D E; do python -m rollout.experiment "$a" --freeze; done
```

只同步冻结的各组目录及 expert 目录到远端 ~/lrx/finance/five，并同步 rollout 模块到 ~/lrx/finance/rollout。不得同步网关配置。确保远端已按上节搭建并锁定相同镜像。启动各组用 python -m rollout.experiment B --workers 4，其他组替换组名。R 另复制 C 的各题 R01 冻结输入，不复制 runs、done 或结果，在独立目录用 rollout.experiment.batch('R',1,None) 重复评测。模型授权仅由本地临时转发器提供。远端在 ~/lrx/finance 下执行 host/bin/python -m rollout.collect，将 five/verified 同步回本地试验目录。失败的判卷保留原记录。python -m rollout.retry 组名 交付编号 可补充通用格式与截图保护说明重试，同一交付不可并发重试。采用按时间顺序首个合法结果。

本地 audit_us.json、audit_cn.json、audit_visual.json 为独立复核记录数组，每条含 key、id、score、why，补测另存 supp_*.json。不可将这些文件交给评审。python -m rollout.controls 在评测后用模型匿名匹配按钮与操作记录，python -m rollout.anchor_audit 离线检查单独因子表。最后执行 python -m rollout.verify_five 构建并用离线 Chromium 核验看板与所有截图链接。日常仅重新生成页面可执行 python -m rollout.dashboard。原始评分和材料留在本地或受控主机。

## V1 客观反例能力回放

执行 `python -m rollout.replay_objective`。使用五题 B 组的冻结输入与有效初判，离线 Chromium 重采证据。首次运行及无缓存时会调用项目模型网关。只重算冻结证据的各阶段评分可执行 `python -m rollout.recover && python -m rollout.recovery_report`。更换批次、模型或代码后请另存旧 recovery 目录以免复用旧样本的页面和模型缓存。看板在 evaluation/v2/five/recovery/index.html。未改线上默认评测入口。

|阶段|累加能力|初查命中 / 16|补测后命中 / 20|补测后误扣 / 143|客观异分对 / 50|
|---|---|---:|---:|---:|---:|
|A|历史 V1 独立自查|15|17|0|30|
|B|Rollcraft 冻结初判|8|10|0|21|
|F|首屏、复算、独立反例和二次确认及首屏专项|12|15|0|22|
|G|按条目核对金融读数和单位|12|15|0|22|
|H|真实下载、悬停扫查、周线范围和越界后恢复|14|18|0|30|
|I|追加页面证据与最终回复隔离|16|20|0|33|

首次 F 中 20 个模型候选经二次复核保留 13 个。更新金融输入后，部分候选重新生成，共 18 个，确认 12 个。初版 I 的 20/20 在部分重审后降为 19/20，新增零彩色像素且操作后有彩色图元时的首屏专项复查后恢复。最终 F 和 G 命中相同，G 提供程序证据，暂未观察到净召回收益。颜色缺乏逐根绘图实测时只保留线索。G 使用 Decimal，按前复权口径检查同日四价，四价相对系数的极差小于 0.0002 且平均偏离 1 超过 0.0005 才作为同尺度异常。此阈值是实验启发式，不能覆盖所有价格或独立证明根因。MA 指标要求字段归属和页面数值匹配。单独因子底稿仅用于补同份交付缺少的窗外基准。H 重放按钮、滚轮和平移操作，浮窗从 DOM 扫查，纯画布浮窗可能读不到。红绿像素消失是边界异常的代理信号，不适用于任意配色。视觉候选另存 ui.json，当前只让有程序证据的交互问题进入评分。I 仅对明确要求页面表述的规则检查可见原文，负数本身不能代替明确的方向结论。

这是对已知五题的配对调试。阶段字母以本节为准。F 至 I 沿用 B 的视觉评分和未被新证据覆盖的客观项。先计算评分，再读取独立抽查和补测作对照。I 是观察 H 漏检后的追加试验。20 项均命中不能推断未知样本的召回率。未在新题上验证，也没有重跑交付 actor 或测试多次复评。页面回放使用本地离线 Chromium，仅提供主 HTML，外部资源依赖和多页交付存在局限。

## 单份交付正式评测入口

在仓库根目录用项目虚拟环境运行。远端需要上文的 Rollcraft 环境、镜像及对应 Unix 用户，浏览器复查使用本机离线 Chromium。首次调用会提交一份经过滤的工作区到指定评测服务器，调用模型网关，并产生本地与远端证据。输出目录必须单独新建，调用时传入尚不存在的路径。

```bash
python -m rollout.evaluate --workspace "$workspace" --query "$query_file" \
  --rules "$rules_file" --output "$new_output" --host ali-codex
```

规则文件沿用 objective、subjective 两组字符串。输入需包含 final_answer.md、delivery.json（files 数组列出交付 HTML）及其文件。入口只读输入，远端浏览器使用 preview 副本；摘要校验遇到被修改的提交、缺项、无效分值或缺失截图时拒收并重跑。云端主判使用不联网容器与临时凭据。终版见 result.json，初判和失败尝试见 verified，分阶段证据与 F/G/H/I 见 recovery。保留 inputs 中到原工作区的链接供同一交付的因子核验，不能用不同数据复用同一目录。已完成主判后可以用同一命令追加 --resume 继续本地处理。传 --visual-audit 额外检查全套交互截图，产生候选，不改变视觉分。默认略过该纯诊断调用。旧入口保持可用。

## 八题留出实验

留出定义仅相对上一轮五题。B 是主判首轮，R、S 各跑每题前两份独立副本。三轮均独立创建浏览器、主评测和盲复核缓存。保留实验完整的视觉候选检查。首轮与复评共 72 个有效判卷，额外的单份入口联调不并入指标。规则与提交按本地冻结输入匹配，远端仅拒收重跑时增加浏览器副本并澄清路径。B、R、S 三轮指标均取每份首个有效判卷。评测不读取 blind_*.json。

1. python -m rollout.holdout --freeze 仅构建冻结交付。将 evaluation/v2/holdout 下的 B、R、S 三目录和 rollout 校验代码同步到远端 ~/lrx/finance 对应 holdout、rollout 目录。不要同步项目配置、历史或盲审资料。
2. python -m rollout.holdout 运行远端主判，python -m rollout.hold_collect --watch 汇集有效结果和截图。python -m rollout.retry_preview 在拒收后隔离截图副本。仅在独立实验目录运行。
3. 依次用 python -m rollout.hold_review B、R、S 三个独立进程采集复查证据。主判和复查均完成后逐组执行 python -m rollout.hold_review B merge（替换 B 为 R、S）。
4. python -m rollout.hold_dashboard 生成同题对照看板。blind_*.json 是独立复核的评分格数组，每行有 key、id、score、why，未抽查项不参与命中或误扣统计。每题固定五份交付，共 80 对。相同产物三次取三对绝对分差，按 16 份等权平均。变分项按任一轮不同计一次。
