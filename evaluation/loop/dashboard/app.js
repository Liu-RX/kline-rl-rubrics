// Loaded only by the mixed dashboard. Rules and verdicts stay in their original order.
window.loopPanel = {
  names: ["视觉","交互","指标计算","行情数据","图表呈现","交付与明细","分析解释"],
  active: "全部",
  matches(q,i) { return this.active==="全部" || this.active===q.categories[i]; },
  tag(q,i) {
    const name=q.categories[i];
    return `<span class="dim-tag dim-${this.names.indexOf(name)}">${name}</span>`;
  },
  flow(steps) {
    return '<ol class="pipe-steps">'+steps.map(([title,body],i)=>
      `<li><b>0${i+1}</b><strong>${title}</strong><p>${body}</p></li>`).join("")+'</ol>';
  },
  origin(q,i) {
    if(i>=q.rules.objective.length) return q.debugNote?"历史视觉三档规则":"通用视觉规则 · 固定加入";
    if(!q.debugNote) return q.anchors[i] || "题面补充项 · 上版没有对应条目";
    const ids=q.mapping[i]||[];
    return ids.map(id=>q.atomic[id-1]).join(" ／ ") || "专项质检补充 · 无对应原子项";
  },
  generation(q) {
    const n=q.rules.objective.length, v=q.rules.subjective.length, dev=q.debugNote;
    const terms=q.rules.objective.concat(q.rules.subjective);
    const steps=dev?[
      ["拆解原始需求",`将题面拆成 ${q.atomic.length} 条客观原子规则，排除来源和检索路径查验。`],
      ["合并同类字段",`${q.mapping.filter(a=>a.length>1).length} 组规则由多个原子项合并。相同位置的字段一起验收，独立操作分别判分。`],
      ["补充专项质检",`匹配 ${q.checks.length} 项质检方法，补充逐日量价核对，细化悬停和操作后的验收条件。`],
      ["形成历史规则集",`${n} 条客观规则与 ${v} 条历史视觉规则合并。同题 ${q.runs.length} 份产物共用 ${n+v} 条规则。`]
    ]:[
      ["读取题面与旧规则",`提取标的、时间窗、价格口径和交付要求。以上版 ${q.anchors.length} 条客观规则为核对清单。`],
      ["逐条改写", "模型按原顺序写成可判定的条件。同处悬停或明细字段合并，排除来源、链接和取数时间查验。"],
      ["校验与补充",`校验主规则数量和非空文本。题面明确但清单遗漏的要求最多补 2 条，本题补入 ${n-q.anchors.length} 条。`],
      ["加入视觉规则",`加入蜡烛遮挡、标注裁切与互遮、坐标轴、页面布局。全题共用 ${n} 条客观和 ${v} 条视觉规则。`]
    ];
    return `<section class="panel pipe" id="generation"><div class="section-head"><h2>Rubrics 生成管线</h2><small>${dev?"调试集 · P0 规则":"留出集 · 本轮规则"}　${terms.length} 条</small></div>
      ${this.flow(steps)}
      <details><summary>查看原始 Query 与逐条合成对照</summary>
        <p>${escapeText(q.query)}</p>
        ${regressionView.table(["编号","类别",dev?"合并前原子规则 / 补充方式":"上一版条件 / 补充方式","最终验收条件"],terms.map((t,i)=>["R"+(i+1),q.categories[i],this.origin(q,i),t]))}
      </details></section>`;
  },
  log(q,r) {
    const ws=r.audit.workspace;
    const link=(folder,text)=>`<a href="${folder}/${r.run_id}.json" target="_blank" rel="noopener">${text}</a>`;
    const details=q.debugNote ? `
      <p><b>原始行情</b>　${escapeText(ws.symbol)} · ${ws.files} 份原始响应，${ws.borrowed||0} 个字段由同题补充。核对底稿后有 ${ws.diff} 个值超出容差。</p>
      <p><b>操作状态</b>　${ws.states.map(escapeText).join("、")}。脚本命中作为复核线索，按实际证据判分。</p>
      ${link("../../p0/market","行情复算")} · ${link("../../p0/browser","操作记录")} · ${link("../../p0/decisions","模型取证与判分")}` : `
      <p><b>行情与交互</b>　从工作目录行情按题面口径复算。前复权价用原价乘当日因子，再除以基准日因子。核对首次悬停、缩放和适用的切换结果。工作目录数据未经过外部独立核验。</p>
      <p><b>绘图核对</b>　${Object.entries(r.series).map(([k,s])=>escapeText(k)+" 匹配 "+s.matched+"/"+s.expected+" 根蜡烛").join("，")}。逐根对比实体与影线的位置，几何吻合仍可能存在整体价格偏移。</p>
      <p><b>视觉复审</b>　默认视图和缩放视图共提供 ${Object.keys(r.crops).length} 张局部截图，记录 ${r.edges.length} 个画布越界候选。再看居中截图，排除滚动未露出的内容和肉眼难辨的贴边。</p>
      <p><b>判分约束</b>　初判模型 ${escapeText(r.model)}。客观项必须返回二值和依据，已确认反证对应项不能通过。独立评审意见供复核，最终按逐条回执计分。</p>
      ${link("../../render/proof","行情与交互")} · ${link("../objective","客观初判")} · ${link("../visual","视觉初判")} · ${link("../review_visual","视觉复审")}`;
    return `<details><summary>查看本份产物的取证方法与原始记录</summary><div class="pipe-log">${details}</div></details>`;
  },
  evaluation(q,r) {
    const dev=q.debugNote, ws=r.audit.workspace, n=q.rules.objective.length;
    const sum=rows=>rows.reduce((acc,x)=>acc+x[0],0);
    const score=sum(r.rows), diffs=dev?[]:r.rows.flatMap(([v,why],i)=>v===r.firstPass[i][0]?[]:
      [["R"+(i+1),q.categories[i],r.firstPass[i][0]+" → "+v,r.firstPass[i][1],why]]);
    const steps=dev?[
      ["读取工作目录",`评测模型选读 ${ws.reads.length} 个文件片段。解析 ${ws.days} 个交易日的行情，按同题记录交叉核对。`],
      ["复算与实测",`核对底稿、复权和适用指标。浏览器采集 ${ws.states.length} 个状态，记录 ${ws.tips} 次完整浮窗读数。`],
      ["专项复判",`模型重评 ${r.audit.reviewed.length} 个客观项，结合实测反证核对操作结果。其余沿用历史判分。`],
      ["汇总历史回执",`本次专项复核新增 ${r.audit.updates.length} 处扣分。视觉沿用历史三档得分，同一根因不重复扣分。`]
    ]:[
      ["准备证据", "读取交付文件、工作目录片段和报告，复用前轮行情复算、逐根绘制记录及浏览器操作结果。"],
      ["分开初判",`模型核查 ${n} 个客观项，并单独查看默认、缩放与局部截图。几何相交只提示可疑位置。`],
      ["独立盲评与复审","独立 Codex 在不看规则和分数的情况下审查产物。评测模型结合反馈和居中截图复看视觉项，复核可疑客观项。"],
      ["核实冲突",`按需核对画布裁切和文字矛盾，保留已确认反证。同一缺陷避免重复扣分。本份初判至终判有 ${diffs.length} 项改分。`]
    ];
    return `<div class="section-head"><h2>评测管线 · ${label(r)}</h2><small>${dev?"历史专项复核 · 未按新版重评":"本轮全量初判与复审"}</small></div>
      ${this.flow(steps)}
      ${this.log(q,r)}
      <div class="pipe-score"><div><strong>客观　${sum(r.rows.slice(0,n))} / ${n}</strong><p>满足得 1 分，不满足得 0 分。</p></div>
      <div><strong>视觉　${sum(r.rows.slice(n))} / ${r.rows.length-n}</strong><p>严重影响 0 分，局部影响 0.5 分，无明显影响 1 分。</p></div>
      <div><strong>${score} ÷ ${r.rows.length} = ${percent(r)}%</strong><p>逐条等权，分类不改变得分。</p></div></div>
      ${diffs.length?`<details><summary>展开 ${diffs.length} 条改判的前后依据</summary>${regressionView.table(["条目","类别","初判 → 终判","初判证据","复核依据"],diffs)}</details>`:""}
      <a class="source-link" href="#comparison">${dev?"专项复核":"独立盲评与反馈"}</a> · <a class="source-link" href="#screen">质检证据</a> · `;
  },
  mount(q,r) {
    if(this.last!==q.id) this.active="全部";
    this.last=q.id;
    find("#comparison").insertAdjacentHTML("beforebegin",this.generation(q));
    const panel=find("#evaluation");
    panel.classList.add("pipe");
    const links=[...panel.querySelectorAll("a")];
    panel.innerHTML=r.agent?agentView.flow(q,r):this.evaluation(q,r);
    panel.append(links[0]," · ",links[1]);
    const cats=["全部",...this.names.filter(x=>q.categories.includes(x))];
    find("#criteria .section-head").insertAdjacentHTML("afterend",
      '<div id="dim-filter" role="group" aria-label="按规则类别筛选">'+cats.map(name=>{
        const rows=r.rows.filter((_,i)=>name==="全部"||q.categories[i]===name);
        const losses=rows.filter(x=>x[0]<1).length;
        return `<button type="button" aria-pressed="${this.active===name}" data-dim="${name}">${name} ${rows.length}<small>${losses?"扣分 "+losses+" 项":"全通过"}</small></button>`;
      }).join("")+'</div><p class="dim-note">每条按主要验收目标归入一类。图表呈现检查图层、颜色与标注等明确要求，视觉检查实际可读性。可叠加「仅看扣分」。</p>');
    find("#dim-filter").onclick=e=>{
      const btn=e.target.closest("[data-dim]");
      if(!btn)return;
      this.active=btn.dataset.dim;
      for(const b of find("#dim-filter").children)b.setAttribute("aria-pressed",b===btn);
      verdicts(find("#loss").checked);
    };
  }
};
