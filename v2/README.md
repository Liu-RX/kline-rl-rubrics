# K 线 V2 离线试验

本目录与旧版入口独立。保留旧奖励，V2 的核心标记和五维结果用于诊断。命令从仓库根运行。配置沿用上级 AGENTS.md 中的 model_config，网关为明文 HTTP，仅用可信网络和允许发送的样本。浏览器页面断网，所选文件片段和截图仍会发送给评测模型。不要传含密钥、个人资料或未脱敏轨迹的文件。

当前调试入口见 [60 份交付实测](pangu.md)。

## 生成和审查

输入是含 id、query 的 JSON 数组。id 使用可信且唯一的文件名。每轮使用新输出路径保留旧版本。内置 catalog.json 仅取专家共性表，如需更新可运行 python3 -m v2.catalog ../K线Rubrics管线金融建议.md。规则摘要和评测目录摘要纳入版本校验。

```sh
uv venv .venv
uv pip install playwright==1.60.0
.venv/bin/playwright install chromium --only-shell
D=evaluation/v2
python3 -m v2.generate --models gemini-3.8-flash --input debug_set.json --out "$D/drafts"
python3 -m v2.review "$D/drafts/gemini-3.8-flash" --out "$D/second"
python3 -m v2.finalize "$D/second" "$D/final"
.venv/bin/python -m unittest v2.test_pipeline
```

generate 输出逐句引用、主维度、观察要求与缺口。review 独立请求模型构造反例和补丁，重新校验后再交 finalize。finalize 按题面拆分视窗操作，编辑建议最多三个主项，专项要求和用户选区计算可追加，门控不直接改均分。相同上游摘要复用编辑记录。校验能查片段映射、逐字槽值、空项、重复文本和非法编号，语义、交易日与参数合法性仍需外部复核。门控范围属试验策略。

## 新 Judge

```sh
.venv/bin/python -m v2.judge SPEC.json PAGE.html NEW_OUTPUT_DIR --workspace WORKSPACE_DIR --reviewer gemini-3.8-flash
```

传入工作区后页面须位于其中，自动加载 final_answer.md。支持多页和本地依赖。可选 --market 是单一标的、同一口径、按日期升序的 CSV，date 为 YYYY-MM-DD，close 必填，volume 以股计，amount 是相同币种实际成交额。拒绝旧过程规则。未接入交易所日历、外部来源可信度判定或 28182 自动选文件。math 目前支持区间收益、收盘最大回撤、末日 MA20 与乖离、VWAP。复杂专项复算仍需增加工具。验证器检查引用和工具类型，不能证明证据语义完全对应。关键公式缺工具时应留未决，未经复核禁止直接用作训练奖励。

Judge 自选工具、顺序和轮次，预算默认 8 轮。可选 reviewer 在核心失败、半分或未决时另起浏览器盲判，--audit-all 可全量复核。冲突暂不发布共识分。未启用 reviewer 时仅有初判。未决项令均分为空。看板不展示密钥或模型请求日志。

## 回放和实测

```sh
python3 -m v2.replay "$D/final" "$D/replay2"
python3 -m v2.fixture
C=$D/control
python3 -m v2.generate --models gemini-3.8-flash --input "$C/queries.json" --out "$C/drafts"
python3 -m v2.review "$C/drafts/gemini-3.8-flash" --out "$C/second"
python3 -m v2.finalize "$C/second" "$C/final"
for name in clean wrong overlay; do
  .venv/bin/python -m v2.judge "$C/second/control.json" "$C/$name.html" "$C/regression/$name" --market "$C/market.csv"
done
.venv/bin/python -m v2.regression
python3 -m v2.report
```

回放只读取旧 standalone 评分，匹配模型只看新旧规则。候选对应关系不可转移评分。regression 只在控制题规则内容不变时重算门控；如生成内容变化，需用新规则重新实测。生成输出、截图和 review.html 在本地，按仓库要求不提交。只读检查已有实验可运行 unittest、regression 和 report。

## 本轮观察

- Gemini、Qwen、DeepSeek 在前三道题分别有 3、3、2 份通过结构校验。后两者长请求初次未能取得完整 JSON，改用关闭思考参数后重试，网关是否实际禁用未知。Gemini 配独立审查暂作默认。独立复核发现 Qwen 额外增加控件或离线要求，DeepSeek 曾写错均线端点。小样本不能判定全局最优。
- 13 题从 204 条初稿，经两轮审查试验及动作拆分，最终 251 条含 8 条诊断。三轮归档加最终回放均用同一组 65 份旧独立结果，逐项核对 2325 个旧分，旧均分 97.86%，满分 23 份。没有原始交付，不能据此估计新版效果。
- 初次控制实验因回执缺截图引用被拒绝。明确证据要求后两页都检出 SVG 黑三角，独立复核认为遮挡严重度可能高估。修复对照页后，完整页 1.0，收益率误写页 0.9（仅 M1），整图遮挡页 0.9（仅 V7）。控制题是合成样本，不能外推真实表现。最后仅用已验证回执重算门控。可选模型盲判分支做了冲突单测，未进行大规模双模型实测。

## 浏览器工具

从仓库根运行 `npm install --prefix .browser-cli agent-browser@0.45.1 --no-audit --no-fund`，再用 `.venv/bin/python -m unittest v2.test_browser` 验证。每份产物使用临时 Chromium profile 和独立 CLI 会话，CLI 只连接 Playwright 启动的本地调试端口。页面本身仍由 Playwright 加载和限制网络。未安装 CLI 时对应调用报错，原 Playwright 操作仍可用。

- agent-browser 的 snapshot 取可访问性树，locate_ref、click_ref、hover_ref 接受快照里的 ref，例如 @e2。diff_snapshot 对比前一次 snapshot 与当前状态。比较后重新拍快照，页面大幅变化时也应刷新引用。文本过长会截断。
- Playwright 的 view 提供画面与 canvas/svg 的视口坐标。hover、zoom、drag 可进入图内；export 捕获并解析下载。Canvas 内绘制的浮窗和遮挡可能不改变可访问性树，需要核对截图。两套工具共享同一页，允许先取快照、用坐标操作、再比较差异。不可把快照无变化直接判为失败。

## 真实交付试验

见 [jinrong 数据准备、盲评和复核说明](jinrong.md)。主评支持 --answer 传入脱敏最终答复，center_chart 将主图居中，click_xy 按坐标点击。仅有一次点击未响应或视口外操作不足以证明交付存在缺陷。
