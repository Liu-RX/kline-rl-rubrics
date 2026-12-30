# K 线原子规则与 Agent 评测

从本目录运行以下命令。需要 uv、Edge、调试集交付目录和本机模型配置。默认路径对应当前工作区，评测、视觉复核和导出可传入 `--dataset` 指向包含 tasks 的目录，模型调用可传入 `--config`。

```powershell
uv run --with playwright python atomic.py
uv run --with playwright python judge_atomic.py
uv run --with playwright python review_visual.py
uv run --with playwright python export_atomic.py
```

题目与交付清单在 [debug_set.json](../examples/debug_set.json)。默认复用已复核的规则。新题按同一结构添加，生成器只读取题面。指定 `--regenerate` 会重新生成并覆盖规则，生成后需检查原子性、漏项和限定条件。每道题的全部产物共用一份规则。

浏览器 agent 在离线页面操作，按需查看截图和附件。客观项为 0 或 1，证据不足时记 0 并说明。视觉复核独立查看默认页、主图细节及居中的窄屏主图，按 0.1 步长给分。总分取所有条目的算术平均值。修改评判提示后使用 `--force`，可用 `--only` 正则限定重测产物。重新运行视觉复核与导出。最终看板位于 `evaluation/atomic/dashboard/index.html`。

调试时独立 Codex agent 应对照原题、截图、操作后状态和附件，检查高分漏判及失败误扣。将发现反馈给生成和判分环节，复跑受影响的产物。

## 历史版加权评测

生成入口为 [generate_kline_rubrics_llm.py](../generate_kline_rubrics_llm.py)。固定参考资料在 [质检知识库](../resources/kline_rubric_knowledge.json)，LLM 指令在 [分阶段提示词](../resources/kline_rubric_prompts.json)。当前调试聚焦股票 K 线，见 [四题试跑 rubrics](../examples/kline_rl_llm_pilot.json) 和 [分阶段运行记录](../kline_rl_llm_pilot_trace.json)。运行输入只有原始 UTF-8 query，文件名只用于标识任务。管线在 rollout 前执行，使用冻结版判据评估同一题的全部副本。

## 三个步骤

| 步骤 | 输入、产出与预算使用 |
| --- | --- |
| 拆解 | 从原题提取用户目标、可独立核验的要求与相关质检经验，并按需要列出明确的公开查证。与后续步骤共用模型预算，至少保留一次起草机会。 |
| 检索 | 从题面选出适用的金融和 K 线质检规则，并载入对应的固定知识卡。公开事实按需调用 Serper，去重并记录超时。 |
| 起草 | 根据原题、质检经验及搜索线索写判据。发布前逐条检查适用规则，扩展已有条目的验收锚点，或为独立缺陷补条目。 |

默认单题单次运行共享 **20 次模型调用和 8 次 Serper**，由 `--model-max`、`--serper-max` 指定。各阶段不设独立额度，失败和模型回退计入模型预算。可选检索或起草重写超时后保留有效的前序结果。搜索结果仅作为来源线索。收费额度和并发由服务网关另行管理。

## 题意如何变成验法

- 拆解使用连续的题面原文作依据，分清显式要求和为正确实现题意必需的条件。跨标的、前复权、预热、收益窗口、清洗和切换各自需要对应证据；图表库、额外文件或固定实现由题意决定。
- 参考库由金融 SFT 质检规则、K 线界面质检规则、历史 rollout 观察和办公类 rubrics 写法整理。历史样本里的具体价格和答案不进入生成请求。 [金融轨迹筛选机制](https://wiki.huawei.com/domains/199092/wiki/424562/WIKI2026101513319252) · [金融 K 线前端产物 Badcase 与筛选规则](https://wiki.huawei.com/domains/199092/wiki/424562/WIKI2026102213478498)
- 验法优先写可以区分结果的状态，而不是泛泛检查“支持”。例如按月切换后先查图、摘要和选择范围是否相符，再用日收盘序列复算对应的收益和回撤；具体取两个月是核验动作，不要求被评产物增加额外材料。
- Serper 搜索词取公开证券、日期与所需公开事实。搜索标题/链接交给起草步骤作为定位指针。判据需要企业行动等确切事实时，最终验收从可信原文核对。

每条适用的产物质检规则在 `reward_map.tasks[].qc_coverage` 绑定一个评分条目，记录质检编号、核查动作及需要的浏览器状态。判据条数和覆盖条数可以不同。回归时可沿同一个条目追查 rubric、证据和判分。原始价题按原始价验证，只有题面涉及复权才加入复权核查；题面要求以原始价呈现且禁止误标复权时，核对实际原始价和标识。对采集工具支持、证据绑定和来源完整性的要求，按取证是否足以支撑判分处理。卷入同一缺陷的多个条目统一归因。

## 运行与交付

```powershell
uv run --no-project --python 3.12 python generate_kline_rubrics_llm.py path/to/query.txt --output task.json --trace task_trace.json
uv run --no-project --python 3.12 python generate_kline_rubrics_llm.py path/to/queries --output rubrics.json --trace rubric_trace.json --reward-map reward_map.json
```

标准库 Python CLI，默认读取金融项目下的 `LLM_serper_config`，也支持 12 月 14 日的两行模型网关配置。模型和备用模型可由 `--model` 和 `--fallback-model` 指定。模型配置未包含 Serper 时，可用 `--serper-config` 从既有配置单独读取搜索服务。调试生成可用 DeepSeek v4 Flash 或 v4.1 Flash 1017。实际产物评分用网关确认的 `deepseek-v4.1-flash-1017`。单题写一个任务对象，批量写任务对象数组。每个对象使用 `task_id / query / rubrics_optimized`，每条判据严格为办公类 `type / item / anchors`。阶段输入和模型用量在 trace 记录，配置凭据不写入产物。可选 reward map 绑定 query、rubric 哈希和列表位置，可以用 [评分脚本](../score_kline.py) 聚合已有判分。

主交付无法使用属于 gated。重大行情错误、核心计算错误和必须的核心交互失效继续按 35、55、75 分封顶，普通展示问题在对应项扣分。原始问题同时造成图、指标及表失败时应保留一个根因。证据不足应待复核。

```powershell
uv run --no-project --python 3.12 python score_kline.py judgement.json --rubrics reward_map.json
```

Windows 的 Serper 出网需要代理时，可在本次 PowerShell 会话先导入对应目标的系统代理。模型网关仍独立直连。

```powershell
$target = [uri]'https://yibuapi.com/serper/search'
$proxy = [Net.WebRequest]::GetSystemWebProxy().GetProxy($target)
if ($proxy.Host -ne $target.Host) { $env:WCX_PROXY = $proxy.AbsoluteUri }
```

对历史产物评估时，从冻结交付用 Edge/Playwright 采集离线浏览器状态，从留存供应商响应独立复算。评分按题冻结 rubric，模型输出匿名产物的逐条判分及证据。证据不足的样本保留分数区间，训练 reward 继续待核。

默认一次请求只评一个匿名副本。完整文本回执无效时，按最多四项一组重试。可为重试配置备用模型，已验证的分组和视觉回执可随检查点复用。重试缺失副本时核对 rubric、证据、评分策略、网关和模型指纹。对于题面未指定的复位、清洗和交付载体，判据以原题的效果及可验结果为准。发布时检查明确的研究问题是否有可核查的结果项。

浏览器先保留初次渲染证据，再独立实测滚轮前后和异常、折叠明细、框选窗口以及可定位的画布标记。框选返回值可对照实际选中窗口的冻结行情复算。若区间价位差能由已核证的同一复权因子错误重现，保留独立的框选行为判定，将数值差异归入行情根因。底部控件有独立拖动记录，支持通过主副图在对应位置的实际日期核对联动。探针覆盖不到的方式仍待核。前复权倒置需同一交付字段多个日期吻合逆算才能形成重大行情根因。首日昨收缺失时，局部涨跌排名和完整区间排名分别检查。可从同题冻结供应商响应提取一致的完整基准，不把其他产物的结论当作行情。DeepSeek 调用默认使用非流式。需要复查流式网关时，在当前会话设置 `KLINE_MODEL_STREAM=1`。

```powershell
uv run --no-project --python 3.12 --with playwright python collect_kline_evidence.py path/to/dataset evaluation/evidence
uv run --no-project --python 3.12 python judge_kline_rollouts.py rubrics.json reward_map.json path/to/dataset evaluation/evidence evaluation/scores --model deepseek-v4.1-flash-1017
```

## 用截图直接评视觉条目

采集默认保存截图。离线浏览器保留默认视图、主图左右悬停、已实测的缩放及缩放后悬停。题面涉及月份切换、明细表或窄屏时补采对应状态。月度画面须经实际控件操作，并观察日期范围收窄至对应月份。若日期范围未证实发生变化，截图保留为缩放尝试。每张图在证据 JSON 中关联产物、状态、视口、鼠标位置（适用时）及 SHA-256。

所有视觉项直接由视觉模型结合原题、rubrics、网页截图及对应结构化证据评分。结构化评分请求只包含行情、计算、交互、证据及交付门槛等其他条目，两路结果汇总后计算总分。视觉回执引用截图编号。判据要求的状态没有支撑截图时保留待核，并记录已有画面上确认的现象。题面明确要求的图内极值标注不可读时，该视觉项失败。仍可读的局部重叠按轻微问题处理。每份产物最多上传 8 张、合计 6 MiB 的截图，`--vision-attempts` 默认 1。

```powershell
uv run --no-project --python 3.12 --with playwright python collect_kline_evidence.py path/to/dataset evaluation/vision_evidence
uv run --no-project --python 3.12 python judge_kline_rollouts.py rubrics.json reward_map.json path/to/dataset evaluation/vision_evidence evaluation/vision_scores --model deepseek-v4.1-flash-1017
```

视觉模型默认使用 `--model`，可通过 `--vision-model` 指定其他支持 Chat Completions 图像输入的模型。可提高 `--vision-attempts` 并用 `--vision-fallback-model` 配置视觉回执失败后的备用模型。视觉网关默认复用 `--config`，也可通过 `--vision-config` 指定。新一轮使用独立的取证和评分目录，便于对照既有回执。截图摘要和两路评分绑定到回执，一路暂时失败时可复用另一侧已经完成的评分。

截图判分会结合默认、760px 和题设有要求的实测状态。可复现的文字裁切、覆盖、极值文字与背景同色、涨跌幅标签反色，以及正式说明与冻结行情的复权日期冲突，都绑定到对应条目。评分回执的 `qc_audit.confirmed_defects` 保留已结构化复现的证据、修正前判分及最终判分。 `qc_audit.coverage` 记录该规则对应条目的判分，一个条目内的多条检查仍共用这个判分。

冻结时保存生成的 rubric 和版本，后续 rollout 的评分与生成分别进行。调试数据与迭代结果见 [调试记录](kline_rl_calibration.md)。旧 [18 题规则匹配结果](../examples/kline_rl_rubrics.json) 可用于比较先前做法。

扩充调试集的题目划分见 [本轮数据划分](../evaluation/expanded/split.json)。迁入样例只用于评估生成管线、取证和评分。生成入口仍只接收 query 及固定知识库。剩余九题此前已经参与审阅，用于同一批历史产物上的二次对照。

12 月 14 日回归包含双标的独立截图、未滚动首屏、报价两态实际下载，以及默认打开时画布未完成初始化的门槛检查。 [12 月 14 日复测](../evaluation/1214_rl_iteration/report.md)

12 月 15 日对六道调试题的十四份产物回归，记录每条质检规则如何进入判据、如何取得正反观察证据，以及确定性核查如何纠正误判。 [质检覆盖回归](../evaluation/qc_coverage_iteration/report.md)

留出复测先独立读题面、交付、冻结行情和浏览器证据，再对照本题 rubric 和最终判分。原生规则的候选命中需核验它指向的截图或操作。发现可复现的问题后以整题为单位迁入调试，成功后再评仍留在对照集的题目。报价切换、滑块及研究附图按实际交互状态和研究载体核对；重试缺失视觉回执可以复用原文本回执。 [留出复测与逐产物台账](../evaluation/holdout_qc_iteration/report.md)

### 39 上的两级评测

生产 rubrics 与 reward map 按原 query 固定。39 的同一 harness 环境先用 Chromium 采集证据并运行原评分器，随后仅对仍影响 reward 的视觉、交互待核项调用受限浏览器 agent。同一条目的两次模型判定、实际动作、截图指纹及原评分回执都可复核。强几何冲突可以阻止视觉通过，历史来源证据缺失保留待核。 [运行方案](../kline_harness/README.md)
