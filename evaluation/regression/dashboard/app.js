// Only the comparison and diagnostic panels differ from the shared dashboard.
window.regressionView = {
  description: '已知样本回归。评测模型根据工作目录、绘图记录和连续交互结果复核相关客观项，保留其余原判。客观项取 0 或 1，视觉项取 0、0.5 或 1，全部等权平均。',
  table(head,rows) {
    return '<div class="table-scroll"><table style="white-space:normal;width:100%"><thead><tr>'+
      head.map(t=>'<th>'+escapeText(t)+'</th>').join('')+'</tr></thead><tbody>'+
      rows.map(row=>'<tr>'+row.map(t=>'<td style="white-space:normal">'+escapeText(t)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
  },
  compare(q,r) {
    const all=window.ATOMIC.flatMap(x=>x.runs);
    const round=v=>(100*v).toFixed(2);
    const scores=q.runs.map(x=>`<button class="query-button" style="background:${x===r?'#d1efea':'#f1f5fa'};color:#153653;width:auto"
      data-run="${x.run_id}" aria-pressed="${x===r}">${label(x)}　${round(x.before)} → ${round(x.score)}　新增扣分 ${x.audit.updates.length}</button>`).join('');
    return `<section class="panel" id="comparison"><h2>客观复核 · ${label(r)}</h2>
      <p>共 ${all.length} 份产物　${all.filter(x=>x.audit.updates.length).length} 份有新增扣分　本份重评 ${r.reviewed.length} 项</p>
      <div style="display:flex;flex-wrap:wrap;gap:6px;margin:14px 0">${scores}</div>
      ${r.changes.length?this.table(['条目','首评 → 新版','验收条件','改判依据'],r.changes.map(c=>['R'+c.rule,(c.old??'新增')+' → '+c.new,q.rules.objective[c.rule-1],c.reason])):'<p>本份没有客观扣分变化。</p>'}
      <details><summary style="cursor:pointer">独立 Codex 盲评与首评对照</summary><p>${escapeText(r.blind)}</p><p>${escapeText(r.note)}</p></details>
      <a class="source-link" href="../../render/dashboard/index.html">留出集首评看板</a></section>`;
  },
  screen(r) {
    const links=[['../evidence','操作与反证'],['../geometry','量价坐标'],['../metrics','指标与方向'],['../../render/proof','首评行情'],['../../render/calls','模型选读文件'],['../../render/draw','首评绘制记录']];
    return `<section class="panel" id="screen"><h2>逐根质检 · ${label(r)}</h2>
      ${this.table(['标的与周期','匹配蜡烛','匹配量柱','价格几何'],Object.entries(r.series).map(([k,v])=>[k.replace('daily','日线').replace('weekly','周线'),v.matched+'/'+v.expected,v.volumeBars+'/'+v.expected,v.status]))}
      ${r.notes.map(s=>'<p>'+escapeText(s)+'</p>').join('')}
      ${Object.entries(r.plots).map(([k,p])=>'<details><summary style="cursor:pointer">'+escapeText(k)+' · 查看逐根坐标</summary>'+this.table(['日期','中心 X','绘制 Y','复算 Y','最大偏差','颜色'],(p.rows||[]).map(x=>[x.day,x.x.toFixed(1),x.observed.map(v=>v.toFixed(1)).join(' / '),x.expected.map(v=>v.toFixed(1)).join(' / '),Math.max(...x.error),x.color]))+'</details>').join('')}
      <p>${links.map(([path,text])=>'<a class="source-link" href="'+path+'/'+r.id+'.json">'+text+'</a>').join('　')}</p></section>`;
  }
};
