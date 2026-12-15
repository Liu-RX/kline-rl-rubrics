(() => {
  const data = window.RUBRIC_DATA;
  const content = document.querySelector("#content");
  const list = document.querySelector("#query-list");
  if (!data?.queries?.length) {
    content.textContent = "找不到本地评测数据。请检查 data.js 是否与页面位于同一目录。";
    return;
  }

  const titles = { dev: "调试集", holdout: "留出对照" };
  const dims = { delivery: "交付门槛", market: "行情", result: "结果与计算", interaction: "交互", evidence: "交付与来源", visual: "视觉" };
  const ratings = { pass: "通过", partial: "部分通过", fail: "失败", unknown: "待核", blocked_by_root: "归入同一根因" };
  const capNames = {
    no_usable_primary_chart: "主图无法使用 · 0 分",
    broken_required_key_operation: "关键操作失效 · 上限 75",
    verified_fake_or_material_market_error: "重大行情错误 · 上限 35",
    material_core_calculation_error_or_absence: "核心计算错误或缺失 · 上限 55",
  };
  const shots = {
    default: "默认图表", first_screen: "未滚动首屏", month: "月度视图", symbol_secondary: "第二标的",
    zoom: "缩放后", zoom_attempt: "缩放尝试", hover_left: "左侧悬停", hover_right: "右侧悬停",
    zoom_left: "缩放后左侧悬停", zoom_right: "缩放后右侧悬停", table: "明细表", narrow: "窄屏",
    observe: "页面初始状态", hover: "鼠标悬停", drag: "拖拽", wheel: "滚轮", resize: "切换视口",
    click: "点击", open: "切换交付页面", reset: "重置",
  };
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
  const scoreLabel = (r) => r.status === "pending"
    ? number.format(r.score_range[0]) + "–" + number.format(r.score_range[1])
    : number.format(r.score_range[0]);
  const runLabel = (r) => r.run_id.split("__").at(-1).toUpperCase();
  const link = (path, title) => '<a class="source-link" href="' + esc(path) + '" target="_blank" rel="noopener">' + esc(title) + '</a>';
  const eligible = (r, filter) => filter === "all" || (filter === "attention" ? r.status === "pending" : r.status === "scored");
  const totals = data.queries.flatMap((q) => q.runs);
  const qc = data.qcSummary;
  const harness = data.harness;
  let query = data.queries.find((q) => q.id === (data.defaultQuery || "kline_08")) || data.queries[0];
  let run = query.runs.find((r) => r.run_id === data.defaultRun) || bestExample(query);
  let group = "all";
  let rubricFilter = "all";
  let runFilter = "all";
  let verdictFilter;
  let renderedDetail;
  let renderedRun;
  let activeShot;

  function bestExample(q) {
    return [...q.runs].sort((a, b) => (a.status === "pending") - (b.status === "pending") || a.score_range[0] - b.score_range[0])[0];
  }

  function matchesGroup(q) {
    if (group === "attention") return q.runs.some((r) => r.status === "pending");
    if (group === "capped") return q.runs.some((r) => r.caps.length);
    return group === "all" || q.group === group;
  }

  function renderList() {
    const search = document.querySelector("#search").value.trim().toLowerCase();
    const shown = data.queries.filter((q) => matchesGroup(q) &&
      (q.title + " " + q.ticker + " " + q.id + " " + q.query).toLowerCase().includes(search));
    list.innerHTML = ["dev", "holdout"].map((g) => {
      const qs = shown.filter((q) => q.group === g);
      if (!qs.length) return "";
      return '<p class="list-label">' + titles[g] + '<span>' + qs.length + '</span></p>' + qs.map((q) =>
        '<button type="button" class="query-button" data-query="' + esc(q.id) + '" aria-current="' + (q === query ? "true" : "false") + '">' +
          '<span>' + esc(q.title) + '</span><small>' + esc(q.ticker || q.id) + '</small>' +
        '</button>').join("");
    }).join("") || '<p class="list-empty">没有匹配的 query</p>';
    document.querySelector("#sidebar-foot").textContent = data.queries.length + " 道 query · " + totals.length + " 份产物";
  }

  const metric = (label, value, hint) => '<div class="metric"><span>' + esc(label) + '</span><strong>' + esc(value) + '</strong><small>' + esc(hint) + '</small></div>';

  function renderQuery() {
    const exact = query.runs.filter((r) => r.status === "scored");
    const pending = query.runs.length - exact.length;
    const avg = exact.length ? number.format(exact.reduce((n, r) => n + r.score_range[0], 0) / exact.length) : "—";
    const distribution = '<section class="panel distribution" id="distribution"><div class="section-head"><div><h2>评分分布</h2><p>横轴为 0–100 分。点击一份产物查看它的逐项结果。</p></div><div class="legend"><span><i class="dot"></i>确定分数</span><span><i class="range-mark"></i>待核区间</span></div></div>' +
        '<div class="charts"><div id="score-track"></div><div class="histogram">' + histogram(exact, pending) + '</div></div></section>';
    const coverage = (qc ? coveragePanel() : "");
    const results = '<section class="panel" id="results"><div class="section-head"><div><h2>逐份评测结果</h2><p>对照同一 query 下的产物、判分依据和截图。</p></div><label class="select-label">评分状态 <select id="run-filter"><option value="all">全部</option><option value="scored">确定分数</option><option value="attention">待核区间</option></select></label></div>' +
        '<div id="run-table"></div><div id="run-detail"></div></section>';
    const criteria = '<section class="panel" id="criteria"><div class="section-head"><div><h2>本题 Rubrics</h2><p>展开条目查看验收锚点和权重。质量条目的权重用于所属维度内计分。</p></div>' + link(query.rubricSource, "查看原始 Rubrics") + '</div>' +
        '<div id="rubric-filters" class="rubric-filters"></div><div id="rubric-list"></div></section>';
    const pipelines = '<div class="pipelines">' + generation() + evaluation() + '</div>';
    renderList();
    content.innerHTML = '<section class="hero" id="overview">' +
      '<div class="hero-meta"><span>' + titles[query.group] + '</span><code>' + esc(query.id) + '</code></div>' +
      '<h1>' + esc(query.title) + '<span>' + esc(query.ticker) + '</span></h1>' +
      '<details class="query-text"><summary>查看原始 Query</summary><p>' + esc(query.query) + '</p></details>' +
      '<div class="version"><span>评测快照</span> <time>' + esc(data.batch) + '</time><code>' + esc(data.rubricVersion) + '</code></div>' +
      '</section>' +
      (harness ? harnessStrip() : qc ? batchStrip() : "") +
      '<div class="metrics">' +
        metric("Rubric 条目", query.rubrics.length, qc ? "质检覆盖补 " + query.coverage.filter((c) => c.appended).length + " 条" :
          "含 " + query.rubrics.filter((r) => r.type === "gated").length + " 项交付门槛") +
        metric("已评产物", query.runs.length, exact.length + " 份确定 · " + pending + " 份待核") +
        metric("平均分", avg, "仅统计确定分数") +
        (qc ? metric("适用质检检查", query.coverage.length, "绑定 " + new Set(query.coverage.map((c) => c.item_id)).size + " 条判据") :
          metric("待核条目", query.runs.reduce((n, r) => n + r.unknown.length, 0), "按每份产物累计")) +
      '</div>' +
      (harness ? criteria + coverage + pipelines + distribution + results
        : distribution + coverage + results + criteria + pipelines) +
      '<footer class="content-foot">' + link(data.sources?.report || "../report.md", "复测报告") +
        link(data.sources?.summary || "../audit_summary.json", "评分汇总与回执索引") + '</footer>';
    document.querySelector("#run-filter").value = runFilter;
    renderRuns();
    renderCriteria();
  }

  function harnessStrip() {
    const { baseline, final, summary } = harness;
    return '<div class="batch-strip harness-batch" aria-label="调试集两级评测对照">' +
      '<span>调试集<strong>' + data.queries.length + ' 题 · ' + totals.length + ' 份产物</strong></span>' +
      '<span>确定分数<strong>' + baseline.scored + ' → ' + final.scored + ' 份</strong></span>' +
      '<span>待核条目<strong>' + baseline.unknown + ' → ' + final.unknown + ' 条</strong><small>涉及 ' +
        baseline.pending + ' → ' + final.pending + ' 份产物</small></span>' +
      '<div class="batch-summary-links">' + link(data.sources.summary, '补评 ' + summary.agent_items + ' 条 · 确认 ' +
        summary.verified_items + ' 条') + link(data.sources.report, "完整复测报告") + '</div></div>';
  }

  function batchStrip() {
    return '<div class="batch-strip">' +
      '<span>本轮 <strong>' + data.queries.length + '</strong> 题 · <strong>' + totals.length + '</strong> 份产物</span>' +
      '<span><strong>' + qc.mappings + '</strong> 条质检映射 · 补 <strong>' + qc.appended + '</strong> 条判据</span>' +
      '<span>回归 <strong>' + qc.passed + '/' + qc.checks + '</strong> 通过</span>' +
      '<span><strong>' + qc.pending + '</strong> 份评分待核</span>' +
      link(data.sources.report, "回归报告") + '</div>';
  }

  function coveragePanel() {
    return '<section class="panel coverage-panel" id="coverage"><div class="section-head"><div>' +
      '<h2>本题质检覆盖</h2><p>每条检查都绑定到可评分的判据。多条检查可以共用一个条目。</p></div>' +
      link(query.mapSource || data.sources.map, "原始规则映射") + '</div>' +
      '<details class="trace"><summary>查看 ' + query.coverage.length + ' 条规则映射</summary>' +
      '<div class="table-scroll"><table class="rule-table"><thead><tr><th>规则</th><th>检查与取证</th><th>评分条目</th></tr></thead><tbody>' +
      query.coverage.map((c) => '<tr><td><code>' + esc(c.rule) + '</code></td><td>' + esc(c.title) +
        '<small class="filename">' + esc(c.method) +
        (c.states.length ? ' · ' + esc(c.states.map((s) => shots[s] || s).join("、")) : '') + '</small></td>' +
        '<td><button class="text-button" type="button" data-criterion="' + esc(c.item_id) + '">' + esc(c.item_id.toUpperCase()) +
        '</button> ' + (c.appended ? badge("补充", "dim") : "") + '</td></tr>').join("") +
      '</tbody></table></div></details></section>';
  }

  function histogram(exact, pending) {
    const bins = [[0, 50, "0–<50"], [50, 70, "50–<70"], [70, 85, "70–<85"], [85, 95, "85–<95"], [95, 101, "95–100"]];
    const counts = bins.map(([lo, hi]) => exact.filter((r) => r.score_range[0] >= lo && r.score_range[0] < hi).length);
    const max = Math.max(1, ...counts);
    return '<h3>确定分数的频数</h3><div class="bins">' + bins.map((bin, i) =>
      '<div class="bin"><div class="bar-lane"><div class="bar' + (counts[i] ? '' : ' empty-bin') + '" style="--height:' + (counts[i] / max * 100) + '%"><span>' + counts[i] + '</span></div></div><small>' +
        esc(bin[2]) + '</small></div>').join("") + '</div><p>' +
      (pending ? pending + " 份待核区间单独显示，不计入频数。" : "共 " + exact.length + " 份确定分数。") + '</p>';
  }

  function renderRuns() {
    document.querySelector("#score-track").innerHTML = '<div class="track-chart"><div class="axis">' +
      [0, 25, 50, 75, 100].map((x) => '<span>' + x + '</span>').join("") + '</div>' +
      query.runs.map((r) => {
        const [lo, hi] = r.score_range;
        const mark = r.status === "pending"
          ? '<i class="plotted-range" style="--lo:' + lo + '%;--hi:' + hi + '%"></i>'
          : '<i class="plotted-point" style="--lo:' + lo + '%"></i>';
        return '<button type="button" class="track-row" data-run="' + esc(r.run_id) + '" aria-pressed="' + (r === run) +
          '" aria-label="' + esc(runLabel(r) + "，" + scoreLabel(r) + " 分" + (r.status === "pending" ? "待核" : "")) +
          '"><span class="run-id">' + runLabel(r) + '</span><span class="track">' + mark + '</span><strong>' + scoreLabel(r) + '</strong></button>';
      }).join("") + '</div>';
    const visible = query.runs.filter((r) => eligible(r, runFilter));
    document.querySelector("#run-table").innerHTML = visible.length ? '<div class="table-scroll"><table><thead><tr><th>产物</th>' +
        (harness ? '<th>第一阶段</th><th>补评后</th>' : '<th>分数</th>') +
        '<th>状态</th><th>待核条目</th><th>上限或门槛</th></tr></thead><tbody>' +
      visible.map((r) => '<tr class="' + (r === run ? "selected" : "") + '"><td><button type="button" class="table-run" data-run="' +
        esc(r.run_id) + '" aria-pressed="' + (r === run) + '">' + runLabel(r) + '</button>' +
        (r.files.length ? '<small class="filename">' + esc(r.files[0]) + '</small>' : "") +
        '</td>' + (harness ? '<td>' + scoreLabel(r.before) + (r.before.status === "pending" ? ' <small class="muted">待核</small>' : "") + '</td>' : "") +
        '<td><strong>' + scoreLabel(r) + '</strong></td><td>' + badge(r.status === "pending" ? "待核" : "已评分", r.status) +
        '</td><td>' + (harness && r.before.unknown.length !== r.unknown.length ? r.before.unknown.length + " → " : "") +
        r.unknown.length + '</td><td>' + (r.caps.length ? esc(r.caps.map((x) => capNames[x] || x).join("、")) : "—") +
        '</td></tr>').join("") + '</tbody></table></div>' : '<p class="empty">这一题没有符合该状态的产物。</p>';
    renderRunDetail();
  }

  function badge(text, kind) {
    return '<span class="badge ' + esc(kind) + '">' + esc(text) + '</span>';
  }

  function renderRunDetail() {
    const target = document.querySelector("#run-detail");
    if (harness && renderedDetail === target && renderedRun === run) return;
    renderedDetail = target;
    renderedRun = run;
    if (!run) {
      target.innerHTML = "";
      return;
    }
    const visual = activeShot || run.screenshots[0];
    const detail = '<div class="run-detail"><div class="detail-head"><div><h3>' + runLabel(run) + ' 的条目判分</h3><code>' +
      esc(run.run_id) + '</code></div><div>' + (harness ? link(run.firstReceipt, "第一阶段回执") + " · " : "") +
      link(run.receipt, harness ? "最终评测回执" : "原始评分回执") + '</div></div>' +
      (run.files.length ? '<details class="files"><summary>交付文件（' + run.files.length + '）</summary><ul>' +
        run.files.map((f) => '<li>' + esc(f) + '</li>').join("") + '</ul></details>' : "") +
      (harness ? scoreExplanation() + '<div id="harness-verdicts">' + harnessVerdicts() + '</div>' + followupPanel()
        : "") + (qc ? runQuality() : "") + (harness ? "" : legacyVerdicts()) +
      (visual ? '<details class="screens" id="screens"><summary>' + (qc ? "评分和质检截图" : "评分引用的截图") +
        '（' + run.screenshots.length + '）</summary><div id="shot-controls"></div><div id="shot-view"></div></details>' : "") +
      '</div>';
    target.innerHTML = harness ? '<div class="product-review-layout">' + productPreview() + detail + '</div>' : detail;
    if (visual) renderShot(visual);
  }

  function productTitle(page) {
    return runLabel(run) + " · " + page.name;
  }

  function productPreview() {
    const pages = run.productPages || [];
    const entry = pages[0];
    const heading = '<h3 id="product-preview-heading">' + runLabel(run) + ' 原始产物</h3>';
    if (!entry) {
      return '<section class="product-preview" aria-labelledby="product-preview-heading">' +
        heading + '<p class="muted">这份产物没有可预览的 HTML。</p></section>';
    }
    const fileControl = pages.length > 1
      ? '<label class="product-picker"><span>交付网页</span><select id="product-page-select">' +
        pages.map((file, i) => '<option value="' + i + '">' + esc(file.name) + '</option>').join("") + '</select></label>'
      : '<span class="product-filename" title="' + esc(entry.name) + '">' + esc(entry.name) + '</span>';
    return '<section class="product-preview" aria-labelledby="product-preview-heading">' +
      '<div class="product-preview-top">' + heading + '<span class="product-score">' + esc(scoreLabel(run)) +
      ' 分' + (run.status === "pending" ? ' · 待核' : '') + '</span></div>' +
      '<div class="product-preview-actions">' + fileControl +
      '<a id="product-page-open" class="source-link" href="' + esc(entry.url) +
      '" target="_blank" rel="noopener">在新标签打开</a></div>' +
      '<iframe id="product-frame" src="' + esc(entry.url) + '" title="' + esc(productTitle(entry)) +
      '" loading="lazy" sandbox="allow-scripts allow-downloads" referrerpolicy="no-referrer"></iframe></section>';
  }

  function scoreExplanation() {
    const { uncappedRange, limits, deductions } = run.scoreBreakdown;
    const scoreRange = uncappedRange?.map((value) => number.format(value));
    const uncapped = scoreRange && [...new Set(scoreRange)].join("–");
    const hasCap = !!(scoreRange && limits.length);
    const ordinaryLoss = Object.values(deductions).reduce((sum, value) => sum + value, 0);
    const showCap = limits.map(({ id, reason }) => '<li><button type="button" class="text-button" data-verdict-jump="' +
      esc(id) + '">' + esc(id.toUpperCase()) + '</button> <span>' + esc(capNames[reason] || reason) + '</span></li>').join("");
    return '<section class="score-explanation" aria-label="分数来源"><h4>分数怎么来的</h4><div class="score-explanation-values">' +
      (hasCap ? '<div><span>封顶前</span><strong>' + esc(uncapped) + '</strong></div>' : '') +
      '<div><span>' + (run.status === "pending" ? "待核区间" : "最终分数") + '</span><strong>' + esc(scoreLabel(run)) + '</strong></div>' +
      (uncappedRange && ordinaryLoss > 0 ? '<div><span>条目扣分合计</span><strong>−' + number.format(ordinaryLoss) + '</strong></div>' : '') +
      '</div>' + (showCap ? '<ul class="score-limit-list" aria-label="触发限制的条目">' + showCap + '</ul>' : '') +
      '<p class="muted">' + (uncappedRange
        ? "条目扣分按封顶前的维度权重计算。同源条目随根因计分。"
        : "交付门槛失败，整份产物计 0 分。") + '</p></section>';
  }

  function verdictAttention(criteria) {
    const rating = run.items[criteria.id]?.rating;
    return rating && rating !== "pass";
  }

  function harnessVerdicts() {
    const attention = query.rubrics.filter(verdictAttention);
    const filter = verdictFilter || (attention.length ? "attention" : "all");
    const { deductions, limits } = run.scoreBreakdown;
    const limiting = new Set(limits.map(({ id }) => id));
    const rank = ({ id }) => limiting.has(id) ? 0 : id in deductions ? 1 : run.items[id]?.root ? 3 : 2;
    const listed = filter === "attention" ? [...attention].sort((a, b) => rank(a) - rank(b)) : query.rubrics;
    const buttons = [["attention", "需关注", attention.length], ["all", "全部条目", query.rubrics.length]];
    return '<div class="score-verdict-tools" role="group" aria-label="筛选条目判分">' + buttons.map(([key, label, count]) =>
      '<button type="button" class="pill" data-verdict-filter="' + key + '" aria-pressed="' + (filter === key) + '">' +
      label + '（' + count + '）</button>').join("") + '</div>' +
      (listed.length ? '<ul class="score-verdict-list">' + listed.map((criteria) => {
        const { id, item } = criteria;
        const row = run.items[id];
        const status = row?.rating || "unknown";
        const hasAgentProof = run.followup.some((check) => check.id === id && check.status === "verified");
        const note = row?.root
          ? '<button type="button" class="text-button" data-verdict-jump="' + esc(row.root) + '">归入 ' +
            esc(row.root.toUpperCase()) + '</button> · 同源归并'
          : limiting.has(id) && !(id in deductions) ? "触发 0 分门槛" : status === "unknown" ? "待补证据" : "";
        return '<li class="score-verdict-row" id="verdict-' + esc(id) + '" tabindex="-1"><header><code>' + esc(id.toUpperCase()) +
          '</code><strong>' + esc(item) + '</strong><span class="score-verdict-rating">' +
          (limiting.has(id) && id in deductions ? badge("触发封顶", "gate") : '') +
          (id in deductions ? '<b>−' + number.format(deductions[id]) + ' 分</b>' : '') +
          badge(row ? (ratings[status] || status) : "无回执", status) + '</span></header>' +
          '<p>' + esc(row?.evidence || "该条目没有评分回执。") + '</p>' + visualObservation(id) + '<footer>' +
          (note ? '<span class="muted">' + note + '</span>' : '') +
          (hasAgentProof ? '<span class="muted">来自 Agent 补评</span>' : '') +
          '<button class="text-button" type="button" data-criterion="' + esc(id) + '">查看 Rubric 锚点</button></footer></li>';
      }).join("") + '</ul>' : '<p class="empty">这份产物的条目均已通过。</p>');
  }

  function visualObservation(id) {
    const observation = run.visualObservations?.[id];
    if (!observation) return "";
    const controls = observation.screens.map((shotId) => {
      const shot = run.screenshots.find((entry) => entry.id === shotId);
      return shot ? '<button type="button" class="text-button" data-shot="' + esc(shotId) + '">' +
        esc(shots[shot.state] || shot.state) + '截图</button>' : "";
    }).join("");
    return '<div class="score-visual-observation"><p><strong>原始视觉观察</strong> ' +
      esc(observation.reason) + '</p>' + (controls ? '<div class="followup-links">' + controls + '</div>' : "") + '</div>';
  }

  function legacyVerdicts() {
    return '<div class="verdicts">' + query.rubrics.map((criteria) => {
        const row = run.items[criteria.id];
        return '<details class="verdict"><summary><code>' + esc(criteria.id.toUpperCase()) + '</code><span>' +
          esc(criteria.item) + '</span>' + (row ? badge(ratings[row.rating] || row.rating, row.rating) : badge("无回执", "unknown")) +
          '</summary><div><p>' + esc(row?.evidence || "该条目没有评分回执。") + '</p>' +
          (row?.root ? '<p class="muted">根因条目 ' + esc(row.root.toUpperCase()) + '</p>' : "") +
          '<button class="text-button" type="button" data-criterion="' + esc(criteria.id) + '">查看 rubric 锚点</button></div></details>';
      }).join("") + '</div>';
  }

  function followupPanel() {
    const statuses = {
      needs_review: "模型意见分歧或回执不足", insufficient_agent_evidence: "缺足够操作证据",
      needs_visual_geometry_review: "视觉与几何证据冲突", too_many_citations: "图片引证超限",
      missing_html_entry: "缺少可检查的 HTML",
    };
    const checks = run.followup;
    const items = checks.map((check) => {
      const criterion = query.rubrics.find((item) => item.id === check.id);
      const stageRatings = check.status === "verified"
        ? badge(ratings[check.rating], check.rating)
        : badge("待核", "pending") + '<small>' + esc(statuses[check.status] || check.status) + '</small>';
      return '<li class="qc-finding"><header><code>' + esc(check.id.toUpperCase()) + '</code><strong>' + esc(criterion?.item) +
        '</strong>' + stageRatings + '</header>' +
        (check.evidence ? '<p>' + esc(check.evidence) + '</p>' : '') +
        (check.status !== "verified" && (check.proposal || check.review) ? '<p class="muted">行动模型 ' +
          esc(ratings[check.proposal] || "—") + ' · 独立复核 ' + esc(ratings[check.review] || "—") + '</p>' : '') +
        '<div class="followup-links"><button class="text-button" type="button" data-criterion="' + esc(check.id) +
          '">查看 Rubric</button>' + check.screens.map((id) =>
            '<button class="text-button" type="button" data-shot="' + esc(id) + '">截图 ' + esc(id.split("-").at(-1)) + '</button>'
          ).join("") + '</div></li>';
    });
    const unresolved = run.unrouted.length
      ? '<p class="followup-note">行情、来源或结果证据待核 · ' + esc(run.unrouted.map((id) => id.toUpperCase()).join("、")) + '</p>' : '';
    return (items.length ? '<details class="qc-findings followup" open><summary>Agent 补评 · ' + checks.length +
      ' 条送评，' + checks.filter((check) => check.status === "verified").length + ' 条确认</summary><ul>' +
      items.join("") + '</ul></details>' : "") + unresolved;
  }

  function runQuality() {
    const findings = run.qcFindings || [];
    const regressions = run.regressions || [];
    const grouped = new Map();
    for (const hit of findings) {
      if (!grouped.has(hit.check_id)) grouped.set(hit.check_id, []);
      grouped.get(hit.check_id).push(hit);
    }
    return (findings.length ? '<details class="qc-findings" open><summary>质检命中（' + grouped.size + ' 项）</summary><ul>' +
      [...grouped].map(([checkId, hits]) => {
        const c = query.coverage.find((item) => item.check_id === checkId);
        const first = hits[0];
        const ids = new Set(hits.flatMap((hit) => [...hit.evidence.matchAll(/\bV\d+\b/g)].map((m) => m[0])));
        const images = run.screenshots.filter((s) => ids.has(s.id));
        const prior = first.prior_rating !== first.rating_applied ? '原判 ' + (ratings[first.prior_rating] || first.prior_rating) : '';
        return '<li class="qc-finding"><header><code>' + esc(c?.rule || checkId) + '</code><strong>' +
          esc(c?.title || checkId) + '</strong>' +
          (prior ? '<span class="muted">' + esc(prior) + ' →</span>' : '') +
          badge(ratings[first.rating_applied] || first.rating_applied, first.rating_applied) + '</header>' +
          [...new Set(hits.map((hit) => hit.evidence))].map((e) => '<p>' + esc(e) + '</p>').join("") +
          '<button class="text-button" type="button" data-criterion="' + esc(first.item_id) + '">查看 ' +
          esc(first.item_id.toUpperCase()) + '</button>' +
          images.map((s) => '<button class="text-button" type="button" data-shot="' + esc(s.id) +
            '">查看截图 ' + esc(s.id) + '</button>').join("") + '</li>';
      }).join("") + '</ul></details>' : '') +
      (regressions.length ? '<details class="regression-list"><summary>本产物回归验收（' + regressions.length + ' 项）</summary><ul>' +
        regressions.map((check) => '<li><span>' + esc(check.title) + '</span>' +
          badge(check.met ? "通过" : "未通过", check.met ? "pass" : "fail") + '</li>').join("") +
        '</ul>' + link(data.sources.acceptance, "完整验收记录") + '</details>' : '');
  }

  function renderShot(shot) {
    activeShot = shot;
    document.querySelector("#shot-controls").innerHTML = run.screenshots.map((s) =>
      '<button type="button" class="pill" data-shot="' + esc(s.id) + '" aria-pressed="' + (s === shot) + '">' +
        esc(s.id + " " + (shots[s.state] || s.state)) + '</button>').join("");
    document.querySelector("#shot-view").innerHTML = '<a href="' + esc(shot.url) +
      '" target="_blank" rel="noopener"><img loading="lazy" src="' + esc(shot.url) + '" alt="' +
      esc(runLabel(run) + " · " + (shots[shot.state] || shot.state)) + '"></a>' +
      (harness ? '<p class="shot-meta muted">' + esc([shot.width ? shot.width + "px" : "",
          shot.kind === "agent" ? "Agent 操作截图" : "第一阶段浏览器截图"].filter(Boolean).join(" · ")) + '</p>' : qc ?
        '<p class="shot-meta muted">' + esc([shot.width + "px", shot.kind === "probe" ? "浏览器质检取证" : "视觉模型输入",
          shot.kind === "model" ? run.visionModel : ""].filter(Boolean).join(" · ")) + '</p>' : '');
  }

  function renderCriteria() {
    const present = [...new Set(query.rubrics.map((r) => r.dimension))];
    const appended = new Set((query.coverage || []).filter((c) => c.appended).map((c) => c.item_id));
    document.querySelector("#rubric-filters").innerHTML = ["all", ...present].map((d) =>
      '<button type="button" class="pill" data-dimension="' + esc(d) + '" aria-pressed="' + (d === rubricFilter) +
        '">' + esc(dims[d] || "全部") + '</button>').join("");
    document.querySelector("#rubric-list").innerHTML = query.rubrics.filter((r) => rubricFilter === "all" || r.dimension === rubricFilter).map((r) =>
      '<details class="rubric" id="rubric-' + esc(r.id) + '"><summary><code>' + esc(r.id.toUpperCase()) + '</code><span>' +
        esc(r.item) + '</span>' + badge(dims[r.dimension] || r.dimension, r.type === "gated" ? "gate" : "dim") +
        '</summary><div><p>' + esc(r.anchors) + '</p><small>' +
        (appended.has(r.id) ? "质检覆盖补充 · " : "") +
        (r.weight ? "维度内权重 " + r.weight : "该门槛失败时，总分为 0") + '</small></div></details>').join("");
  }

  function step(title, description, meta = "") {
    return '<li><div><strong>' + esc(title) + '</strong>' + (meta ? '<small>' + esc(meta) + '</small>' : "") + '</div><p>' + esc(description) + '</p></li>';
  }

  function generation() {
    const g = query.generation;
    const count = (key) => g.calls.filter((stage) => stage === key).length;
    return '<section class="panel flow" id="generation"><div class="section-head"><div><h2>Rubric 生成管线</h2><p>输入原始 query，输出冻结的办公类格式条目。</p></div></div><ol>' +
      step("拆解需求", "识别用户目标、交付、行情口径、计算与交互。", count("decompose") + " 次模型") +
      step("检索质检依据", qc ? "按题面选适用的金融和 K 线质检规则，载入固定知识卡。按需用 Serper 定位公开事实。" :
        "先选用固定质检知识；信息有缺口时按需调用模型和 Serper。", count("retrieve") + " 次模型 · " + g.searches + " 次检索") +
      step("起草与校验", qc ? "逐条将适用质检规则绑定到判据和验收方式，缺少承接项时补条目，再冻结同题标准。" :
        "生成 type、item、anchors 和计分映射，校验后冻结供所有副本使用。", count("draft") + " 次模型") + '</ol>' +
      '<details class="trace"><summary>查看本题拆解（' + g.requirements.length + ' 条）</summary><ul>' +
      g.requirements.map((r) => '<li>' + esc(r) + '</li>').join("") + '</ul></details>' +
      '<div class="flow-foot"><span>每题上限 20 次模型 · 8 次 Serper</span>' + link(query.traceSource, "原始生成轨迹") + '</div></section>';
  }

  function evaluation() {
    if (harness) {
      return '<section class="panel flow" id="evaluation"><div class="section-head"><div><h2>39 Harness 两级评测</h2>' +
        '<p>同题各份产物共用同一份冻结 Rubric。</p></div></div><ol>' +
        step("第一阶段 · 常规取证与判分", "在 39 上用 Chromium 实测产物。文本模型核对结构化证据，视觉模型读取实测截图，原评分器合并后给出分数或待核区间。", "DeepSeek + Gemini") +
        step("第二阶段 · Agent 对待核项补评", "只派发视觉与交互待核项。模型在独立浏览器中选控件、操作、看截图并引用具体证据。行情或来源类待核保留原记录。", "每条最多 7 轮行动") +
        step("独立核验证据并重算", "复核模型查验同一条 Rubric 的截图和操作。通过视口、动作及几何冲突检查后更新待核项，再由原评分器重算。", "Gemini 3.8 Flash") +
        '</ol><div class="flow-foot"><code>' + esc(data.judgeVersion) + '</code><code>' + esc(harness.commit) + '</code>' +
        link(data.sources.workflow, "运行方案") + link(data.sources.verification, "逐份回执核验") + '</div></section>';
    }
    return '<section class="panel flow" id="evaluation"><div class="section-head"><div><h2>产物评测管线</h2><p>同题各份产物使用同一套冻结 rubric。</p></div></div><ol>' +
      step("锁定 Query 与 Rubric", "按 rubric 哈希绑定本题与逐份产物的评分回执。") +
      step("浏览器取证与行情复算", "实际操作缩放、悬停、切换和导出，采集页面状态、截图及冻结行情复算结果。") +
      step("文本与视觉判分", "文本模型核查结构化证据，视觉模型直接依据对应状态截图判定。失败回执支持分组重试或备用模型。") +
      step("合并条目与算分", qc ? "确定性复现的缺陷回写到对应条目。同源错误归并，按严重度处理门槛及封顶，缺证据的条目保留待核。" :
        "处理同源缺陷、交付门槛和严重度上限。关键证据不足时保留分数区间。") + '</ol>' +
      '<div class="flow-foot"><span>主模型 deepseek-v4.1-flash-1017</span>' +
        (qc ? '<code>' + esc(data.judgeVersion) + '</code>' : '') +
        link("../../../kline_rl_workflow.md", "工作流文档") + '</div></section>';
  }

  document.querySelector("#search").addEventListener("input", renderList);
  document.addEventListener("change", (event) => {
    if (event.target.id === "product-page-select") {
      const page = run.productPages[Number(event.target.value)];
      if (page) {
        const frame = document.querySelector("#product-frame");
        frame.src = page.url;
        frame.title = productTitle(page);
        document.querySelector("#product-page-open").href = page.url;
      }
      return;
    }
    if (event.target.id !== "run-filter") return;
    runFilter = event.target.value;
    if (!run || !eligible(run, runFilter)) {
      run = query.runs.find((r) => eligible(r, runFilter));
      verdictFilter = undefined;
      activeShot = undefined;
    }
    renderRuns();
  });
  document.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    if (button.dataset.group) {
      group = button.dataset.group;
      document.querySelectorAll("[data-group]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.group === group));
      renderList();
    } else if (button.dataset.query) {
      query = data.queries.find((q) => q.id === button.dataset.query);
      run = bestExample(query);
      verdictFilter = undefined;
      rubricFilter = "all";
      runFilter = "all";
      activeShot = undefined;
      renderQuery();
      window.scrollTo({ top: document.querySelector("#main").offsetTop, behavior: "instant" });
      list.querySelector('[aria-current="true"]')?.focus({ preventScroll: true });
    } else if (button.dataset.run) {
      run = query.runs.find((r) => r.run_id === button.dataset.run);
      verdictFilter = undefined;
      activeShot = undefined;
      if (!eligible(run, runFilter)) {
        runFilter = "all";
        document.querySelector("#run-filter").value = "all";
      }
      const parent = button.closest("#score-track") ? "#score-track" : "#run-table";
      renderRuns();
      document.querySelector(parent + ' [aria-pressed="true"]')?.focus({ preventScroll: true });
      if (parent === "#score-track") document.querySelector("#results").scrollIntoView({ block: "start" });
    } else if (button.dataset.verdictFilter) {
      verdictFilter = button.dataset.verdictFilter;
      const panel = document.querySelector("#harness-verdicts");
      panel.innerHTML = harnessVerdicts();
      panel.querySelector('[aria-pressed="true"]')?.focus({ preventScroll: true });
    } else if (button.dataset.verdictJump) {
      const item = document.getElementById("verdict-" + button.dataset.verdictJump);
      item?.focus({ preventScroll: true });
      item?.scrollIntoView({ block: "center" });
    } else if (button.dataset.dimension) {
      rubricFilter = button.dataset.dimension;
      renderCriteria();
      document.querySelector('#rubric-filters [aria-pressed="true"]')?.focus({ preventScroll: true });
    } else if (button.dataset.criterion) {
      rubricFilter = "all";
      renderCriteria();
      const item = document.querySelector("#rubric-" + button.dataset.criterion);
      item.open = true;
      item.querySelector("summary").focus({ preventScroll: true });
      item.scrollIntoView({ block: "center" });
    } else if (button.dataset.shot) {
      renderShot(run.screenshots.find((s) => s.id === button.dataset.shot));
      const screenshots = document.querySelector("#screens");
      if (!screenshots.open) {
        screenshots.open = true;
        screenshots.scrollIntoView({ block: "start" });
      }
      document.querySelector('#shot-controls [aria-pressed="true"]')?.focus({ preventScroll: true });
    }
  });
  renderQuery();
})();
