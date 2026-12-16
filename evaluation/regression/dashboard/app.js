// Only the comparison and diagnostic panels differ from the shared dashboard.
window.regressionView = {
  description: window.LOOP ? '已知样本回归 · 全量重评后结合独立盲评与绘图证据复核。客观项 0 或 1，四项视觉各取 0、0.5 或 1，全部等权平均。旧版仅两项视觉，总分口径有变化。' : '已知样本回归。评测模型根据工作目录、绘图记录和连续交互结果复核相关客观项，保留其余原判。客观项取 0 或 1，视觉项取 0、0.5 或 1，全部等权平均。',
  table(head,rows) {
    return '<div class="table-scroll"><table style="white-space:normal;width:100%"><thead><tr>'+
      head.map(t=>'<th>'+escapeText(t)+'</th>').join('')+'</tr></thead><tbody>'+
      rows.map(row=>'<tr>'+row.map(t=>'<td style="white-space:normal">'+escapeText(t)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
  },
  compare(q,r) {
    const all=window.ATOMIC.filter(x=>!x.debugNote).flatMap(x=>x.runs);
    const round=v=>(100*v).toFixed(2);
    const scores=q.runs.map(x=>`<button class="query-button" style="background:${x===r?'#d1efea':'#f1f5fa'};color:#153653;width:auto"
      data-run="${x.run_id}" aria-pressed="${x===r}">${label(x)}　${round(x.before)} → ${round(x.score)}　新增扣分 ${x.audit.updates.length}</button>`).join('');
    if(window.LOOP) {
      const changes=r.rows.flatMap(([v,why],i)=>v<1 || v!==r.firstPass[i][0] ?
        [['R'+(i+1),r.firstPass[i][0]+' → '+v,r.rules[i],why]]:[]);
      return `<section class="panel" id="comparison"><h2>旧版 → 本轮复评 · ${label(r)}</h2>
        <p>${all.length} 份产物 · 满分 ${all.filter(x=>x.before===1).length} → ${all.filter(x=>x.score===1).length} 份 · 当前重评 ${r.rows.length} 项</p>
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin:14px 0">${scores.replaceAll('新增扣分','改判扣分或视觉扣分')}</div>
        ${changes.length?this.table(['条目','本轮初判 → 复评','验收条件','扣分或改判依据'],changes):'<p>本轮无扣分或改判。</p>'}
        ${Object.keys(r.crops).length?'<details open><summary>标注与蜡烛相交候选 · 以实际遮挡为准</summary>'+Object.entries(r.crops).map(([k,p])=>'<figure style="display:inline-block;margin:8px;max-width:95%"><img style="max-width:100%" src="'+p+'"><figcaption>'+escapeText(k)+'</figcaption></figure>').join('')+'</details>':''}
        ${r.edges.length?this.table(['边界候选','文字范围 X / Y（像素）','画布宽 × 高'],r.edges.map(x=>[x.text,x.box.map(Math.round).join(', '),x.size.join(' × ')])):''}
        <details><summary>独立 Codex 盲评与模型反馈</summary><p>${escapeText(r.blind)}</p><h3>模型反馈（边界与数值复核前）</h3><p>${escapeText(r.note)}</p></details>
        <a class="source-link" href="../../regression/dashboard/index.html">查看旧版回归看板</a></section>`;
    }
    return `<section class="panel" id="comparison"><h2>客观复核 · ${label(r)}</h2>
      <p>共 ${all.length} 份产物　${all.filter(x=>x.audit.updates.length).length} 份有新增扣分　本份重评 ${r.reviewed.length} 项</p>
      <div style="display:flex;flex-wrap:wrap;gap:6px;margin:14px 0">${scores}</div>
      ${r.changes.length?this.table(['条目','首评 → 新版','验收条件','改判依据'],r.changes.map(c=>['R'+c.rule,(c.old??'新增')+' → '+c.new,q.rules.objective[c.rule-1],c.reason])):'<p>本份没有客观扣分变化。</p>'}
      <details><summary style="cursor:pointer">独立 Codex 盲评与首评对照</summary><p>${escapeText(r.blind)}</p><p>${escapeText(r.note)}</p></details>
      <a class="source-link" href="../../render/dashboard/index.html">留出集首评看板</a></section>`;
  },
  screen(r) {
    const links=[['../evidence','操作与反证'],['../geometry','量价坐标'],['../metrics','指标与方向'],['../../render/proof','首评行情'],['../../render/calls','模型选读文件'],['../../render/draw','首评绘制记录']];
    if(window.LOOP) {
      links.slice(0,3).forEach(x=>x[0]='../../regression/'+x[0].slice(3));
      links.push(['../probes','遮挡候选'],['../edges','边界测量'],['../visual','视觉初判'],['../review_visual','视觉复审']);
    }
    return `<section class="panel" id="screen"><h2>逐根质检 · ${label(r)}</h2>
      ${this.table(['标的与周期','匹配蜡烛','匹配量柱','价格几何'],Object.entries(r.series).map(([k,v])=>[k.replace('daily','日线').replace('weekly','周线'),v.matched+'/'+v.expected,v.volumeBars+'/'+v.expected,v.status]))}
      ${r.notes.map(s=>'<p>'+escapeText(s)+'</p>').join('')}
      ${Object.entries(r.plots).map(([k,p])=>'<details><summary style="cursor:pointer">'+escapeText(k)+' · 查看逐根坐标</summary>'+this.table(['日期','中心 X','绘制 Y','复算 Y','最大偏差','颜色'],(p.rows||[]).map(x=>[x.day,x.x.toFixed(1),x.observed.map(v=>v.toFixed(1)).join(' / '),x.expected.map(v=>v.toFixed(1)).join(' / '),Math.max(...x.error),x.color]))+'</details>').join('')}
      <p>${links.map(([path,text])=>'<a class="source-link" href="'+path+'/'+r.id+'.json">'+text+'</a>').join('　')}</p></section>`;
  }
};
