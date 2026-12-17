const queries = window.ATOMIC;
const find = selector => document.querySelector(selector);
let query = window.LOOP ? queries[0] : queries.find(q => q.id === "kline_05") || queries[0];
let dataset = "all";
let run = query.runs[0];
let group = "all";
const escapeText = value => String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const label = item => item.run_id.split("__")[1].toUpperCase();
const percent = item => (100 * item.score).toFixed(2);

function sidebar() {
  const term = find("#search").value.toLowerCase();
  const visible = queries.filter(q => (dataset==="all" || dataset===q.group) && (group === "all" || q.runs.some(r =>
    group === "loss" ? r.score < 1 : group === "changed" ? r.audit.updates.length : r.rows[q.rules.objective.length][0] < 1)) &&
    [q.title,q.id,q.query,q.ticker].join(" ").toLowerCase().includes(term));
  find("#query-list").innerHTML = visible.map(q =>
    `<button class="query-button" data-id="${q.id}" aria-current="${q === query}">
      <span>${escapeText(q.title)}</span><small>${window.LOOP?(q.debugNote?"调试 · ":"留出 · "):""}${escapeText(q.ticker)}</small></button>`).join("");
  if(window.LOOP){
    find("#sidebar-foot").textContent = visible.length+" 道 query · "+visible.flatMap(q=>q.runs).length+" 份产物";
    return visible;
  }
  find("#sidebar-foot").textContent = queries.length + " 道 query · " + queries.flatMap(q => q.runs).length + " 份产物";
}

function verdicts(lossOnly) {
  const count = query.rules.objective.length;
  const rules = query.rules.objective.concat(query.rules.subjective);
  const order = rules.map((_, i) => i).sort((a,b) => run.rows[a][0] - run.rows[b][0]);
  find("#verdicts").innerHTML = order.filter(i => (!lossOnly || run.rows[i][0] < 1) && (!window.loopPanel || loopPanel.matches(query,i))).map(i => {
    const [score, evidence] = run.rows[i];
    return `<tr><td>${i < count ? "客观" : "主观"} R${String(i+1).padStart(2,"0")}${window.loopPanel?loopPanel.tag(query,i):""}</td>
      <td style="white-space:normal">${escapeText(rules[i])}</td><td style="color:${score < 1 ? "#b54708" : "#067564"}"><strong>${score}</strong></td>
      <td>${run.agent?`<a data-evidence="${run.rows[i][2]}" href="#tool${run.rows[i][2]}">E${run.rows[i][2]}</a>　`:""}${escapeText(evidence)}</td></tr>`;
  }).join("") || '<tr><td colspan="4">当前筛选下没有扣分项</td></tr>';
}

function visualComparison() {
  const offset = query.rules.objective.length;
  const items = query.rules.subjective.map((rule,i) => {
    const [score,reason] = run.rows[offset+i];
    const [previous,oldReason] = run.previousVisual[i];
    return `<tr><td>${escapeText(rule)}</td><td>${previous}</td>
      <td style="color:${score === 1 ? "#067564" : "#b54708"}"><b>${score}</b></td>
      <td>${escapeText(reason)}
        <details><summary style="cursor:pointer">上次依据${run.repeat ? "与复测" : ""}</summary>
          <p>${escapeText(oldReason)}</p>
          ${run.repeat ? `<p>复测 ${run.repeat[i][0]} 分　${escapeText(run.repeat[i][1])}</p>` : ""}
        </details></td></tr>`;
  }).join("");
  const stats = [["previous","原 0.1 分档"],["binary","二值模拟"],["three","三档重评"]].map(([key,name]) => {
    const row = window.THREE[key];
    return `<tr><td>${name}</td><td>${row.average.toFixed(2)}</td><td>${row.spread.toFixed(2)}</td>
      <td>${row.distance.toFixed(2)}</td><td>${row.ties} / 130</td><td>${row.full} / 65</td></tr>`;
  }).join("");
  const scores = query.runs.map(r => `<button class="query-button" style="background:${r===run ? "#e0f2ef" : "#f3f6fa"};color:#153653;width:auto"
    data-run="${r.run_id}" aria-pressed="${r===run}">${label(r)}　${(100*r.previousScore).toFixed(2)} → ${percent(r)}</button>`).join("");
  const distribution = window.THREE.visual;
  const ranges = queries.map(q => {
    const [oldRange,binaryRange,newRange] = window.THREE.queries[q.title];
    return `<tr><td><button type="button" class="table-run" data-id="${q.id}">${escapeText(q.title)}</button></td>
      <td>${oldRange.toFixed(2)}</td><td>${binaryRange.toFixed(2)}</td><td>${newRange.toFixed(2)}</td></tr>`;
  }).join("");
  return `<section id="visual" class="panel"><h2>视觉重评 · ${label(run)}</h2>
    <p>1 分　正常可读　　0.5 分　轻微干扰　　0 分　影响核心阅读或操作</p>
    <div style="display:flex;flex-wrap:wrap;gap:6px;margin:14px 0">${scores}</div>
    <div class="table-scroll"><table style="min-width:700px"><thead><tr>
      <th style="width:28%">视觉项</th><th>原分</th><th>三档</th><th>重评依据</th></tr></thead><tbody>${items}</tbody></table></div>
    <p>评判截图　${run.visualShots.map(id => `<a class="source-link" target="_blank" rel="noopener" href="${run.shots[id]}">${escapeText(id)}</a>`).join("　")}</p>
    <h3>全调试集 · 百分制</h3>
    <div class="table-scroll"><table><thead><tr><th>方案</th><th>均分</th><th>同题平均极差</th><th>同题平均两两分差</th><th>同分对数</th><th>满分产物</th></tr></thead>
    <tbody>${stats}</tbody></table></div><p>二值模拟将原视觉项低于 1 的判为 0。三档由模型重新看图评判，客观项沿用合并版。复测只用于观察稳定性。</p>
    <p>视觉项分布　正常 ${distribution[1] || 0}　轻微 ${distribution[0.5] || 0}　明显 ${distribution[0] || 0}</p>
    <details><summary style="cursor:pointer">逐题比较最高分与最低分之差</summary>
    <table><thead><tr><th>Query</th><th>原 0.1 分档</th><th>二值模拟</th><th>三档重评</th></tr></thead>
    <tbody>${ranges}</tbody></table></details></section>`;
}

function objectiveAudit() {
  const audit = run.audit;
  const ws = audit.workspace;
  const evidence = ws ? `<div style="padding:14px;background:#eff8f7;border-radius:10px;overflow-wrap:anywhere">
    <strong>Workspace · ${escapeText(ws.symbol)}　${ws.vendor}　${ws.days} 个交易日</strong>
    <p>原始响应 ${ws.files} 份 · 日线底稿 ${ws.days} 行 · OHLCV 和已解析均线超出容差 ${ws.diff} 个值 · 完整浮窗读数 ${ws.tips} 次</p>
    <p>${ws.borrowed ? '同题补充 '+ws.borrowed+' 个字段，详见行情文件' : '逐日行情取自本份工作目录'}。各工作目录按同题交易日核对，供应商差异单列。</p>
    <p>已采集 ${ws.states.map(escapeText).join(' / ')}${ws.brush?' · 框选 '+ws.brush+' 次':''}</p>
    <details><summary style="cursor:pointer">评测模型读取了 ${ws.reads.length} 个文件片段</summary>${ws.reads.map(escapeText).join('<br>')}</details>
    <p>${[['market','原始值与复算'],['browser','浏览器记录'],['decisions','模型取证及判分'],...(ws.feedback?[['feedback','操作复评']]:[])].map(([k,v])=>'<a class="source-link" href="../'+k+'/'+run.run_id+'.json">'+v+'</a>').join('　')}
    <a class="source-link" href="../common/${query.id}.json">同题行情</a>
    ${ws.outside?'<a class="source-link" href="../outside/'+run.run_id+'.json">窗外底稿 '+ws.outside+' 行（含预热或上下文）</a>':''}
    ${ws.indicators?'<a class="source-link" href="../indicators/'+run.run_id+'.json">浮窗指标 '+ws.indicators+' 个读数</a>':''}
    ${ws.review?'<a class="source-link" href="../review/'+run.run_id+'.json">异常复判</a>':''}</p></div>` : '';
  const stats = window.DEBUG_STATS || window.QC;
  const rules = query.rules.objective;
  const changes = audit.updates.map(({index,category,previous,reason}) =>
    `<tr><td>R${index+1}<br>${category}</td><td style="white-space:normal">${escapeText(rules[index])}</td>
    <td>${escapeText(reason)}${previous ? `<details><summary style="cursor:pointer">上次通过依据</summary>${escapeText(previous[1])}</details>` : ""}</td></tr>`).join("");
  const scores = query.runs.map(r => `<button class="query-button" style="background:${r===run ? "#d1efea" : "#f1f5fa"};color:#153653;width:auto"
    data-run="${r.run_id}" aria-pressed="${r===run}">${label(r)}　${(100*r.before).toFixed(2)} → ${percent(r)}　新增扣分 ${r.audit.updates.length}</button>`).join("");
  const related = audit.flags.map(([i,text])=>`<li>R${escapeText(i)}　${escapeText(text)}</li>`).join("");
  const checks = query.checks.map(c=>`<tr><td>${escapeText(c.code)}</td>
    <td style="white-space:normal">${escapeText(c.item || "主图正常绘制")}</td>
    <td>${escapeText(c.method)}</td><td>${c.targets.map(i=>"R"+i).join("、")}</td></tr>`).join("");
  return `<section class="panel" id="comparison"><h2>客观复核 · ${label(run)}</h2>
    <p>全调试集 ${stats.products} 份　客观零分项 ${stats.before} → ${stats.after}　${stats.affected} 份出现新增扣分</p>
    <div style="display:flex;flex-wrap:wrap;gap:6px;margin:14px 0">${scores}</div>
    ${changes ? `<div class="table-scroll"><table style="min-width:690px"><thead><tr><th>变化</th><th style="width:34%">验收条件</th><th>新增扣分依据</th></tr></thead><tbody>${changes}</tbody></table></div>` : "<p>本次复核未新增扣分。</p>"}
    ${related ? `<details open><summary>同一根因的下游影响，沿用原分</summary><ul>${related}</ul></details>` : ""}
    ${evidence}
    <p>本份重评 ${audit.reviewed.length} 个客观项　${audit.reference ? "有冻结行情复算记录" : "缺少可对齐的冻结行情，行情真值未核实"}　
      <a class="source-link" href="${audit.proof}">浏览器与复算证据</a></p>
    <p>边界测试截图　${["initial","zoom","pan"].filter(k=>run.shots[k]).map((k,i)=>
      `<a class="source-link" target="_blank" rel="noopener" href="${run.shots[k]}">${["默认","滚轮缩放","拖到边界"][i]}</a>`).join("　")}</p>
    <details><summary style="cursor:pointer">本题规则变化与质检方法</summary>
    <ul>${Object.entries(query.changes).map(([i,note])=>`<li>R${i}　${escapeText(rules[i-1])}</li>`).join("")}</ul>
    <p>候选条目按适用条件匹配，具体重评范围和证据见逐项回执。</p>
    <div class="table-scroll"><table><thead><tr><th>编号</th><th>质检规则</th><th>核对方法</th><th>候选条目</th></tr></thead>
    <tbody>${checks}</tbody></table></div></details></section>`;
}

function compareRules() {
  if(run.agent) return agentView.compare(query,run);
  if(query.debugNote) return objectiveAudit().replace('客观复核 ·','调试集历史复核 ·')
    .replace('<p>全调试集',`<p><strong>${escapeText(query.debugNote)}</strong></p><p>沿用 P0 评测规则和得分，未按新版重评。以下为全调试集`)
    .replace(/href="\.\.\/(?!\.\.\/)/g,'href="../../p0/');
  if (window.regressionView) return regressionView.compare(query,run);
  if (window.QC) return objectiveAudit();
  if (window.THREE) return visualComparison();
  if (!query.mapping) return "";
  const additions = query.rules.objective.filter((_,i) => !query.mapping[i].length)
    .concat(query.rules.subjective.slice(3));
  const merged = query.mapping.map((ids,i) => {
    if (ids.length < 2) return "";
    return `<details style="margin:.6rem 0"><summary style="cursor:pointer">
      <b style="color:#076b65">${ids.length} 合 1</b>　${escapeText(query.rules.objective[i])}</summary>
      <ul>${ids.map(id => `<li>R${id}　${escapeText(query.atomic[id-1])}</li>`).join("")}</ul></details>`;
  }).join("");
  return `<section class="panel" id="comparison"><div class="section-head"><h2>规则变化</h2>
    <span>旧版 ${Object.keys(query.old).length} 条　原子版 ${query.atomic.length+3} 条　本版 ${run.rows.length} 条</span></div>
    <h3>补回或加强的检查</h3><ul style="line-height:1.8">${additions.map(v=>`<li>${escapeText(v)}</li>`).join("")}</ul>
    <h3>同类项合并</h3>${merged}
    <details style="margin-top:1rem"><summary style="cursor:pointer">查看旧版全部规则（含已排除的来源项）</summary>
      <ol>${Object.values(query.old).map(v=>`<li>${escapeText(v)}</li>`).join("")}</ol></details></section>`;
}

function screening() {
  if(run.agent) return agentView.evidence(run);
  if (window.regressionView && !query.debugNote) return regressionView.screen(run);
  if (!run.screen) return "";
  const qc = run.screen;
  const status = {pass:"脚本通过",fail:"触发风险",unknown:"证据不足"}[qc.decision];
  const examples = [...new Set(qc.signals.map(s => s.text || s.a).filter(Boolean))].slice(0,5);
  const reasons = qc.reasons.map(r => r.rule || r.reasons?.join(", ") || r.check).filter(Boolean);
  const batch = queries.flatMap(q => q.runs).filter(r=>r.screen);
  const breakdown = ["pass","fail","unknown"].map(key=>batch.filter(r=>r.screen.decision===key).length);
  const library = window.SCREENING.map(check => {
    const hits = batch.filter(r => r.screen.titles.includes(check.title)).length;
    const conditions = check.conditions.map(c => c.f + " " + c.op + " " + Number(c.t.toFixed(4))).join(" & ");
    return `<tr><td>${escapeText(check.title)}</td><td>${hits}</td><td style="overflow-wrap:anywhere">${escapeText(conditions)}</td></tr>`;
  }).join("");
  return `<section class="panel" id="screen"><div class="section-head"><h2>${label(run)} · 脚本质检</h2>
    <strong>${status} · ${qc.titles.length} 条命中</strong></div>
    <p>${escapeText(qc.titles.join("、") || "未命中硬性筛选条件")}</p>
    ${reasons.length ? `<p>需复核　${escapeText(reasons.join(" · "))}</p>` : ""}
    ${examples.length ? `<p>涉及文字　${escapeText(examples.join(" · "))}</p>` : ""}
    <p>脚本检查 900 × 460 和 1280 × 900 两种视口。命中项供 Agent 看图复核，同一问题只在对应规则计分。</p>
    <p>${query.debugNote?"所选调试案例":"全调试集"}　${breakdown[0]} 份通过　${breakdown[1]} 份触发风险　${breakdown[2]} 份证据不足</p>
    <details style="margin:1rem 0"><summary style="cursor:pointer">查看 13 条脚本规则的命中分布</summary>
      <div class="table-scroll"><table><thead><tr><th>规则</th><th>命中产物数</th><th>触发条件</th></tr></thead>
      <tbody>${library}</tbody></table></div><p>只统计脚本明确命中的规则。复核线索单独列出，同一份产物可命中多条。</p></details>
    <a class="source-link" href="${qc.report}">脚本原始报告</a> · <a class="source-link" href="../../combined/library.json">13 条规则及阈值</a></section>`;
}

function render() {
  sidebar();
  const count = run.rows.length;
  const obstruction = run.rows[query.rules.objective.length];
  const sum = run.rows.reduce((n,row) => n+row[0],0).toFixed(1);
  const spec = run.audit?.workspace ? (query.debugNote ? "../../p0/spec" : "../spec") : run.screen ? "../published" : "../rules";
  const receipt = query.debugNote ? run.receipt.replace(/^\.\.\//,"../../p0/") : run.receipt;
  const metrics = [["客观项",query.rules.objective.length],["主观项",query.rules.subjective.length],
    ["本题均分", (query.runs.reduce((n,r) => n+r.score,0)/query.runs.length).toFixed(4)], [label(run)+" 得分",run.score.toFixed(4)]];
  find("#content").innerHTML = `
    <section class="hero" id="overview"><div class="hero-meta"><span>${query.group === "dev" ? "调试集" : "留出对照"}</span><code>${query.id}</code></div>
      <h1>${escapeText(query.title)}<span>${escapeText(query.ticker)}</span></h1>
      <details class="query-text"><summary>查看原始 Query</summary><p>${escapeText(query.query)}</p></details></section>
    <div class="metrics">${metrics.map(([name,value]) => `<div class="metric"><span>${name}</span><strong>${value}</strong></div>`).join("")}</div>
    ${compareRules()}
    <section id="distribution" class="panel"><h2>评分分布</h2><div class="track-chart">
      ${query.runs.map(r => `<button class="track-row" data-run="${r.run_id}" aria-pressed="${run === r}">
        <span class="run-id">${label(r)}</span><span class="track"><i class="plotted-point" style="--lo:${percent(r)}%"></i></span>
        <strong>${percent(r)}%</strong></button>`).join("")}</div>
      ${run.audit?.workspace ? '<a class="source-link" href="../../qc_audit/dashboard/index.html">上一版客观质检看板</a>' : window.QC ? '<a class="source-link" href="../../combined/three_level/index.html">上一版三档看板</a>' :
        window.THREE ? `<p>${label(run)}　合并版 ${run.previousScore.toFixed(4)}　三档版 ${run.score.toFixed(4)}　<a class="source-link" href="../dashboard/index.html">合并版看板</a></p>` :
        run.screen ? `<p>${label(run)}　原子版 ${run.before.toFixed(4)}　合并版 ${run.score.toFixed(4)}　<a class="source-link" href="../../atomic/dashboard/index.html">原子版看板</a> · <a class="source-link" href="../../harness_follow_up/dashboard/index.html">旧版看板</a></p>` : ""}</section>
    <section class="panel" id="results"><div class="section-head"><h2>${label(run)} · 原始产物</h2>
      <select id="pages">${run.pages.map((file,i) => `<option value="${i}">${escapeText(file)}</option>`).join("")}</select></div>
      ${obstruction[0] < 1 ? `<p style="padding:12px;background:#fff5e5;color:#873907;border-radius:6px"><strong>主图遮挡 · ${obstruction[0]} 分</strong>　${escapeText(obstruction[1])}　<a class="source-link" target="_blank" rel="noopener" href="${run.shots.D}">查看主图细节</a></p>` : ""}
      <div class="product-preview"><a class="source-link" id="open" target="_blank" rel="noopener">在新标签打开</a>
      <iframe id="product-frame" title="原始产物" sandbox="allow-scripts allow-downloads"></iframe></div>
      <div class="section-head"><h3>Agent 取证</h3><select id="shots">${Object.keys(run.shots).map(id =>
        `<option>${escapeText(id)}</option>`).join("")}</select></div><p id="action"></p>
      <a target="_blank" rel="noopener" id="zoom"><img style="width:100%;max-height:620px;object-fit:contain" id="image" alt="操作后截图"></a></section>
    ${screening()}
    <section class="panel" id="criteria"><div class="section-head"><h2>逐项判分 · ${sum} / ${count} = ${run.score.toFixed(4)}</h2>
      <label><input type="checkbox" id="loss"> 仅看扣分</label></div>
      <div class="table-scroll"><table style="white-space:normal;table-layout:fixed;width:100%"><thead><tr>
      <th style="width:112px">条目</th><th>Rubric</th><th style="width:70px">分数</th><th>判分依据</th></tr></thead><tbody id="verdicts"></tbody></table></div></section>
    <section class="panel" id="evaluation"><h2>评测管线</h2><p>${query.debugNote ? "调试集历史评测 · P0 工作目录行情复算和交互复核，视觉沿用历史三档判分。与留出集规则不同。" : window.regressionView ? regressionView.description : window.QC ? "重新运行客观取证及质检代码，Agent 按新规则和实测矛盾重评相关条目。沿用三档视觉判分及其余原有判定，全部等权平均。" :
      window.THREE ? `${run.model} 只接收视觉规则和原浏览器截图，独立判定 0、0.5、1 三档。客观项复用原分，全部等权平均。` :
      `按题拆分规则，排除来源查验。每份产物由 ${run.model} 选择浏览器动作，查看渲染截图、交互状态和交付文件。客观项取 0 或 1，主观项步长 0.1，全部等权平均。`}</p>
      ${run.screen && !window.THREE && !window.QC ? "<p>合并字段全部满足得 1 分。沿用未改动项的 Agent 回执，重新评判字段组、补充项与视觉项。</p>" : ""}
      <a class="source-link" href="${receipt}">逐项回执</a> · <a class="source-link" href="${spec}/${query.id}.json">本题 Rubrics</a></section>`;
  find("#pages").onchange = event => {
    find("#product-frame").src = find("#open").href = run.links[event.target.value];
  };
  find("#shots").onchange = event => {
    const id = event.target.value;
    find("#image").src = find("#zoom").href = run.shots[id];
    const action = run.actions[id] || id;
    find("#action").textContent = typeof action === "string" ? action : JSON.stringify(action);
  };
  for (const selector of ["#pages","#shots"]) find(selector).dispatchEvent(new Event("change"));
  if(window.loopPanel) loopPanel.mount(query,run);
  find("#loss").onchange = event => verdicts(event.target.checked);
  verdicts(false);
}

find("#search").oninput = sidebar;
document.addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  const {id,run:runId,group:filter} = button.dataset;
  if (button.dataset.set) {
    dataset=button.dataset.set;
    for (const item of document.querySelectorAll("[data-set]")) item.setAttribute("aria-pressed",item===button);
    const visible=sidebar();
    if(visible.length && !visible.includes(query)) find("#query-list button").click();
  } else if (filter) {
    group = filter;
    for (const item of document.querySelectorAll("[data-group]")) item.setAttribute("aria-pressed",item === button);
    sidebar();
  } else if (id || runId) {
    if (id) query = queries.find(q => q.id === id);
    run = query.runs.find(r => r.run_id === runId) || query.runs[0];
    render();
    if (id) window.scrollTo(0,0);
  }
});
render();
