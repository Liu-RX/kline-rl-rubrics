# K 线客观质检回归

在[本地看板](dashboard/index.html)选择“新扣分”，可查看每份产物的原判、改判、取证文件与操作截图。基线为上一版三档视觉结果。本次保持 340 个视觉判分不变。

## 结果

13 题各 5 份产物。原有 370 条客观规则，按题新增 10 条因子披露一致性、4 条范围指示同步规则。对 65 份产物逐一运行质检，模型重判新增、修订或工具发现异常的 354 项，其余沿用原判。17 份产物共新增 23 处客观扣分，涉及 9 题。其中 7 处来自新增规则，16 处来自原规则验收不足。另记录 3 处同一错误引起的下游影响，避免重复扣分。

|指标|上一版|本次|
|---|---:|---:|
|客观零分项|7 / 1850|30 / 1920|
|总分均值|98.06%|97.15%|
|满分产物|26|17|
|同题同分对数|36 / 130|22 / 130|
|同题两两平均分差（百分点）|2.35|3.04|
|各题最高最低分差均值（百分点）|4.87|6.23|

每份总分为全部条目得分之和除以条目数。新增条目会改变分母。同题每组五份组成十对。区分度变化只描述本调试集。

## 为什么会漏判

- 合并规则时按照固定清单追加，缺少对适用检查的逐项核对。排除外部来源核验时也遗漏了产物自己披露的因子日期与比值。现将适用检查关联到评分项，保留每题映射到 spec。按题适用并在产物披露时验证，不要求补写来源。
- 前一版沿用了部分通过结论，检查停留在控件、标题或说明。现实际解析导出文件、分别核对表头和坐标轴、执行缩放和边界拖动、复算因子切换日及展示精度。工具发现交给模型结合证据判分。
- 同事的 13 条脚本侧重显示与交互。核对 HTML 哈希后复用了原采集记录，重新运行分析得到 8 份通过、51 份风险、6 份未知。风险和未知均不直接扣分。另对 65 份产物重新取证并保存初始、缩放、拖动共 195 张截图。

## 复核与反馈

|产物|复核证据|总分变化（百分制）|
|---|---|---:|
|英伟达 R01|两种口径实际下载的 CSV 各 229 行全部列数错位，表头 11 列，样例拆为 14 列|98.33 → 95.16|
|沃尔玛 R02|3 月 20 日仍用旧因子，收盘 118.7767，复算 119.02。报告称 3 月 23 日才切换|96.55 → 90.00|
|耐克 R01|缩放成功后继续拖动，画布非透明采样从 953 降到 0 并报错。另有跳空事件前窗口不足和因子日期错误|96.43 → 86.21|
|南山铝业 R01|副图轴用万手，题目要求股，浮窗另按手验收。均线偏差和末日乖离率也有误|100 → 93.02|
|君正集团 R02|拖动后主图变为 05-20 至 06-24，底部范围仍从 05-15 开始|94.12 → 92.45|
|烽火通信 R03|摘要写 27 个交易日，逐日表实际有 28 个|100 → 97.87|

独立 Codex 复核后将预热与观察期分句检查，避免将烽火通信 R02 的 19 个预热日误当作观察期天数。重新取证核算君正集团四象限计数 3、6、8、15，烽火通信末日理论调仓约 81.32 股，按整手向零取整为 0 股。相关项目保留通过。补测连续操作发现耐克 R01 的拖动故障后，将边界拖动加入回归并再次生成规则和评判。

## 范围与限制

沃尔玛 R04、耐克 R05 缺少可比的冻结行情复算结果，只能验证交付内部证据和实际操作。规则映射只能发现已定义检查的遗漏，不能证明所有业务分支都已覆盖。例如烽火通信样本没有实际触发调仓边界限制。尚未重新评判全部原有通过项。

## 本地复跑

从仓库根目录运行，依赖原调试集、三档结果、冻结行情、同事脚本及采集目录、本地模型配置。分析时使用空的输出目录。原始交付、判分缓存、截图和看板数据留在本地。

```powershell
uv run --with playwright --with numpy --with pillow python -X utf8 evaluation/combined/engine/run.py analyze --manifest evaluation/combined/manifest.json --work-root evaluation/qc_audit/screen --capture-dir evaluation/combined/screen_v10/capture --workers 5
uv run --with playwright python -X utf8 collect_kline_evidence.py ../1209-SFTcheckpoint-rollout/pangu_stage2_kline_delivery_20261208/pangu_stage2_kline_delivery_20261208 evaluation/qc_audit/evidence --jobs 7 --no-visual-screens --query kline_02 --query kline_04 --query kline_05 --query kline_07 --query kline_08 --query kline_09 --query kline_extra_K01 --query kline_extra_K02 --query kline_extra_K03 --query kline_extra_K04 --query kline_extra_K08 --query kline_extra_K09 --query kline_extra_K10
uv run --with playwright python -X utf8 qc_navigation.py
uv run python -X utf8 qc_replay.py
uv run python -X utf8 judge_qc_replay.py
uv run --with playwright python -X utf8 publish_qc.py
```
