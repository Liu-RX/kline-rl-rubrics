# Carbon High 固定截图对照

复用 V15 的 8 份问题页、2 份通过对照，每页 8 张图。只测缺陷发现，含偏好风险。历史 Flash、Neon High 的具体问题匹配沿用 issues.txt，Carbon 经独立逐条复核。未重跑正式判分。

|范围|Flash|Neon High|Carbon High|
|---|---:|---:|---:|
|共同成功的 9 页|4/21|9/21|8/21|
|补齐后的 10 页|5/22|10/22|8/22|
|问题页候选|32|73|42|
|对照页候选|7|14|10|

Carbon 在 32768 上限首轮成功 7 页，n04 和 n05 重试后成功，n07 三次截断或无正文。单独改上限为 65536 后成功，实际输出 32554，不能确定是提高上限还是随机波动使其成功。十份成功返回的平均 completion_tokens 为 25226，Neon 为 17974，不含失败请求开销。Carbon 命中均在 Neon 已有命中中。n05 压住静态刻度不等于压住动态日期。n08 的成交量单位问题不替代题面五项指标。未标问题不能直接计误报。

在保留本地参考资料的仓库根目录复现。原有结果会跳过。独立核对后把按 issues.txt 顺序排列的候选编号写入 high/gemini-4-carbon/matches.json，未命中用 0，对照用空数组。n07 只在原预算失败时补测。

```sh
.venv/bin/python -m experiments.qc.judge --high --model gemini-4-carbon --workers 10 n02 n03 n04 n05 n06 n07 n08 n09 n26 n27
.venv/bin/python -m experiments.qc.judge --high --model gemini-4-carbon --high-limit 65536 n07
.venv/bin/python -m experiments.qc.carbon_report
```
