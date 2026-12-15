const queries = window.ATOMIC;
const find = selector => document.querySelector(selector);
let query = queries.find(q => q.id === "kline_05") || queries[0];
let run = query.runs[0];
let group = "all";
const escapeText = value => String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
const label = item => item.run_id.split("__")[1].toUpperCase();
const percent = item => (100 * item.score).toFixed(2);

function sidebar() {
  const term = find("#search").value.toLowerCase();
  const visible = queries.filter(q => (group === "all" || q.runs.some(r =>
    group === "loss" ? r.score < 1 : r.rows.at(-3)[0] < 1)) &&
    [q.title,q.id,q.query,q.ticker].join(" ").toLowerCase().includes(term));
  find("#query-list").innerHTML = visible.map(q =>
    `<button class="query-button" data-id="${q.id}" aria-current="${q === query}">
      <span>${escapeText(q.title)}</span><small>${escapeText(q.ticker)}</small></button>`).join("");
  find("#sidebar-foot").textContent = queries.length + " 道 query · " + queries.flatMap(q => q.runs).length + " 份产物";
}

function verdicts(lossOnly) {
  const count = query.rules.objective.length;
  const rules = query.rules.objective.concat(query.rules.subjective);
  const order = rules.map((_, i) => i).sort((a,b) => run.rows[a][0] - run.rows[b][0]);
  find("#verdicts").innerHTML = order.filter(i => !lossOnly || run.rows[i][0] < 1).map(i => {
    const [score, evidence] = run.rows[i];
    return `<tr><td>${i < count ? "客观" : "主观"} R${String(i+1).padStart(2,"0")}</td>
      <td style="white-space:normal">${escapeText(rules[i])}</td><td style="color:${score < 1 ? "#b54708" : "#067564"}"><strong>${score}</strong></td>
      <td>${escapeText(evidence)}</td></tr>`;
  }).join("") || '<tr><td colspan="4">全部满分</td></tr>';
}

function render() {
  sidebar();
  const count = run.rows.length;
  const sum = run.rows.reduce((n,row) => n+row[0],0).toFixed(1);
  const metrics = [["客观项",query.rules.objective.length],["主观项",query.rules.subjective.length],
    ["本题均分", (query.runs.reduce((n,r) => n+r.score,0)/query.runs.length).toFixed(4)], [label(run)+" 得分",run.score.toFixed(4)]];
  find("#content").innerHTML = `
    <section class="hero" id="overview"><div class="hero-meta"><span>${query.group === "dev" ? "调试集" : "留出对照"}</span><code>${query.id}</code></div>
      <h1>${escapeText(query.title)}<span>${escapeText(query.ticker)}</span></h1>
      <details class="query-text"><summary>查看原始 Query</summary><p>${escapeText(query.query)}</p></details></section>
    <div class="metrics">${metrics.map(([name,value]) => `<div class="metric"><span>${name}</span><strong>${value}</strong></div>`).join("")}</div>
    <section id="distribution" class="panel"><h2>评分分布</h2><div class="track-chart">
      ${query.runs.map(r => `<button class="track-row" data-run="${r.run_id}" aria-pressed="${run === r}">
        <span class="run-id">${label(r)}</span><span class="track"><i class="plotted-point" style="--lo:${percent(r)}%"></i></span>
        <strong>${percent(r)}%</strong></button>`).join("")}</div></section>
    <section class="panel" id="results"><div class="section-head"><h2>${label(run)} · 原始产物</h2>
      <select id="pages">${run.pages.map((file,i) => `<option value="${i}">${escapeText(file)}</option>`).join("")}</select></div>
      ${run.rows.at(-3)[0] < 1 ? `<p style="padding:12px;background:#fff5e5;color:#873907;border-radius:6px"><strong>主图遮挡 · ${run.rows.at(-3)[0]} 分</strong>　${escapeText(run.rows.at(-3)[1])}　<a class="source-link" target="_blank" rel="noopener" href="${run.shots.D}">查看主图细节</a></p>` : ""}
      <div class="product-preview"><a class="source-link" id="open" target="_blank" rel="noopener">在新标签打开</a>
      <iframe id="product-frame" title="原始产物" sandbox="allow-scripts allow-downloads"></iframe></div>
      <div class="section-head"><h3>Agent 取证</h3><select id="shots">${Object.keys(run.shots).map(id =>
        `<option>${escapeText(id)}</option>`).join("")}</select></div><p id="action"></p>
      <a target="_blank" rel="noopener" id="zoom"><img style="width:100%;max-height:620px;object-fit:contain" id="image" alt="操作后截图"></a></section>
    <section class="panel" id="criteria"><div class="section-head"><h2>逐项判分 · ${sum} / ${count} = ${run.score.toFixed(4)}</h2>
      <label><input type="checkbox" id="loss"> 仅看扣分</label></div>
      <div class="table-scroll"><table style="white-space:normal;table-layout:fixed;width:100%"><thead><tr>
      <th style="width:112px">条目</th><th>Rubric</th><th style="width:70px">分数</th><th>判分依据</th></tr></thead><tbody id="verdicts"></tbody></table></div></section>
    <section class="panel" id="evaluation"><h2>评测管线</h2><p>按题拆分规则，排除来源查验。每份产物由 ${run.model} 选择浏览器动作，查看渲染截图、交互状态和交付文件。客观项取 0 或 1，主观项步长 0.1，全部等权平均。</p>
      <a class="source-link" href="${run.receipt}">逐项回执</a> · <a class="source-link" href="../rules/${query.id}.json">本题 Rubrics</a></section>`;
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
  find("#loss").onchange = event => verdicts(event.target.checked);
  verdicts(false);
}

find("#search").oninput = sidebar;
document.addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  const {id,run:runId,group:filter} = button.dataset;
  if (filter) {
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
