const requestedRun=new URLSearchParams(location.search).get('run');
if(requestedRun)window.addEventListener('DOMContentLoaded',()=>{
 const q=window.ATOMIC.find(x=>x.runs.some(r=>r.run_id===requestedRun));
 if(!q)return;
 document.querySelector('[data-id="'+q.id+'"]').click();
 document.querySelector('#comparison [data-run="'+requestedRun+'"]').click();
 document.getElementById('comparison').scrollIntoView();
});
window.agentView={
 compare(q,r){
  const a=r.agent;
  const rows=r.rows.flatMap(([v,why,e],i)=>v<1||a.first[i][0]!==v?[[q.categories[i]+" R"+(i+1),a.first[i][0]+" → "+v,why,"E"+e]]:[]);
  return `<section id="comparison" class="panel pipe"><div class="section-head"><h2>Agent 复核 · ${label(r)}</h2><small>本轮初判 → 复核终判</small></div>
  <div style="display:flex;flex-wrap:wrap;gap:6px">${q.runs.map(x=>`<button class="query-button" style="width:auto;background:${r===x?'#d1efea':'#eef3f8'};color:#153653" data-run="${x.run_id}" aria-pressed="${r===x}">${label(x)}　${(100*x.agent.first.reduce((s,v)=>s+v[0],0)/x.rows.length).toFixed(2)} → ${percent(x)}</button>`).join("")}</div>
  <p>本题沿用原有验收条件。历史看板得分 ${(r.before*100).toFixed(2)}%，本轮初判后改分 ${a.changed.length} 项。<a href="#screen">查看工具记录</a></p>
  <details><summary>不含历史答案和盲评意见的客观自查 · ${Object.keys(a.standalone).length} 项风险</summary>
  <p>单独统计初判和反例自查命中的客观项，供评估无人反馈时的检出能力。下方终判另结合盲评与历史反证。</p>
  ${regressionView.table(["规则","自查依据","终判"],Object.entries(a.standalone).map(([k,v])=>["R"+k,v,r.rows[Number(k)-1][0]]))}
  <p>无反馈模式综合得分 ${(100*a.soloScore).toFixed(2)}%，含视觉专项检查。</p>
  <a href="../standalone/${r.run_id}.json">无反馈回执</a> · <a href="../runs/${r.run_id}/self.json">反例自查记录</a> ${a.conflicts?` · <a href="../runs/${r.run_id}/conflicts.json">差异复算</a>`:""} ${a.hasExport?` · <a href="../runs/${r.run_id}/export.json">实时导出复测</a>`:""}</details>
  ${rows.length?regressionView.table(["类别与编号","初判 → 终判","最终依据","记录"],rows):'<p>无扣分或改判。</p>'}
  <details open><summary>独立 Codex 盲评</summary><p>${escapeText(a.blind)}</p></details>
  <details><summary>评测 Agent 对盲评的反馈（专项裁决前）</summary><p>${escapeText(a.feedback)}</p></details>
  ${Object.entries(r.shots).filter(([k])=>k.startsWith("局部")).map(([k,p])=>`<a href="${p}"><img style="max-width:100%;margin:4px" src="${p}" alt="${escapeText(k)}"></a>`).join("")}
  </section>`;
 },
 evidence(r){
  const a=r.agent;
  const names={view:"查看页面",hover:"悬停",zoom:"缩放",read:"只读文件",verify:"行情与底稿复算记录",market:"按区间复算",qc:"质检脚本记录",replay:"历史操作记录",scroll:"滚动",reset:"刷新",click:"点击",select:"选择",drag:"拖动",archive:"历史截图",inspect:"局部遮挡核查",delivery:"页面与导出解析",crosscheck:"专项核对"};
  const goals=[...a.plans,...a.reviewPlans];
  names.conflict="专项反证与复算";
  names.download="实时下载与列数检查";
  return `<section class="panel pipe" id="screen"><h2>取证轨迹 · ${label(r)}</h2>
   <p>初判 ${a.plans.length} 轮工具调用，复核追加 ${a.reviewPlans.length} 轮自主操作。固定补充证据也单独列出。展开查看参数与结果摘要。</p>
   ${a.steps.map(x=>{
    const g=goals.find(p=>p.start===x.id);
    const used=r.rows.flatMap((v,i)=>v[2]===x.id?['R'+(i+1)]:[]);
    return `${x.id===a.firstCount+1?'<h3>复核与专项核对</h3>':''}${g?'<div class="pipe-log">'+escapeText(g.goal||'追加取证')+'</div>':''}
    <details id="tool${x.id}"><summary>E${x.id}　${names[x.call.tool]||'未识别的调用'}　${x.error?'调用失败':used.join(' · ')}</summary>
    <p>${escapeText(JSON.stringify(x.call))}</p><p>${escapeText(x.summary)}</p>${x.image?'<a href="'+x.image+'"><img style="max-width:100%;max-height:520px" src="'+x.image+'"></a>':''}
    ${x.call.tool==='conflict'?`<a href="../runs/${r.run_id}/conflicts.json">完整实测证据</a>`:""}</details>`;
   }).join("")}
   <a class="source-link" href="../runs/${r.run_id}/decision.json">初判记录</a> · <a class="source-link" href="../runs/${r.run_id}/review.json">复审记录</a> ${a.resolved?` · <a href="../runs/${r.run_id}/resolve.json">专项裁决</a>`:""}</section>`;
 },
 flow(q,r){
   const a=r.agent;
   return `<h2>评测管线 · ${label(r)}</h2>${loopPanel.flow([
    ["自主规划", "模型获得题面、规则、文件目录和工具清单。初判不提供历史得分或盲评意见。"],
    ["调用工具", "模型选读文件、查看截图、操作离线页面。可调取冻结行情、全表核查和历史浏览器记录，也能指定日期复算。"],
    ["观察与补查", "根据工具返回调整下一步。初判必须读文件、查看页面、调取复算、执行交互或局部检查。每条提交证据编号。"],
    ["盲评与反馈", "独立 Codex 检查产物。复审参考盲评和历史反证，可再调用工具。按需追加局部看图和争议项复验。"]
   ])}<p>${escapeText(a.model)} · 客观 0 或 1，视觉 0、0.5 或 1。全部等权。${r.rows.reduce((s,x)=>s+x[0],0)} ÷ ${r.rows.length} = ${percent(r)}%。</p>
   <p>历史证据来自同批工作目录和页面，未验证外部行情真值。工具记录反映实际抽查范围，未覆盖所有操作组合。</p>
   <a class="source-link" href="../../loop/dashboard/index.html">上版看板</a> · `;
 }
};
document.addEventListener("click",e=>{
 const link=e.target.closest("[data-evidence]");
 if(link) document.getElementById("tool"+link.dataset.evidence).open=true;
});
