const {queries,summary:s}=window.TRIO;
const $=id=>document.getElementById(id);
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const pct=v=>v==null?'—':(v*100).toFixed(2)+'%';
const score=v=>(v*100).toFixed(2);
const label=r=>r.id.split('__')[1].toUpperCase();
const options=values=>values.map(x=>'<option>'+esc(x)+'</option>').join('');
const table=(headers,rows)=>'<div class="table-scroll"><table><thead><tr>'+headers.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.join('')+'</tbody></table></div>';
const tr=(cells,cls='',attr='')=>'<tr class="'+cls+'" '+attr+'>'+cells.map(x=>'<td>'+x+'</td>').join('')+'</tr>';
const bar=(v,color='')=>`<div class="metric-line">${pct(v)}<span><b class="${color}" style="width:${100*v}%"></b></span></div>`;
const models=Object.keys(s.models);
let q=queries.find(x=>x.id==='kline_05')||queries[0],r=q.runs[0];
const total=s.metrics['全部条目'][3];
$('overview').innerHTML=`<div class="hero-meta"><span>独立判分</span> ${queries.length} 道题 · ${s.products} 份产物 · ${total.total} 次逐项对照</div>
<h1>三模型联合筛查 <span>Gemini / Qwen / DeepSeek</span></h1>
<p>以此前结合 Codex 盲评的复核终判为参照。三者并集检出 ${total.tp} / ${total.tp+total.fn} 项，漏掉 ${total.fn} 项，另有 ${total.fp} 项参照未扣。每条按同一份产物、同一规则编号去重。</p>`;
$('foot').textContent=queries.length+' 道 query · '+s.products+' 份产物';
$('scope').innerHTML=options(Object.keys(s.metrics));
$('method').innerHTML=`<p>${Object.values(s.models).map(esc).join(' · ')}。三者读取同一份题面、规则、默认图、主图、窄屏图及适用的局部截图，共享冻结行情、自动质检和操作记录。每份产物各自选择一至两轮额外工具，不共享其他模型结论。复核终判仅用于事后对照，可能存在错漏。</p>
<p>得分不足 1 计为发现问题。并集取三者逐条最低分，两票取中位数，三票一致取最高分。表中按产物统计时，只要有任一条被当前策略标记，就筛出整份。准确率计算是否扣分一致的比例，精确率表示标记中有多少得到参照支持，漏筛率按参照扣分项计算。未区分 0 与 0.5 的严重程度差异。</p>
<p>测评以同一批已知样本为基础。参照包含此前 Gemini 判分和独立复核，自动质检证据与本次部分共用，不能替代独立标注真值。</p>`;
function metrics(){
 const data=s.metrics[$('scope').value], best=data.slice(0,3).reduce((a,b)=>a.tp>=b.tp?a:b),union=data[3];
 const draw=ms=>table(['模型或策略','筛出','命中','漏筛','误报','漏筛率','精确率','准确率','F1'],ms.map(m=>tr([m.name,m.flags,m.tp,m.fn,m.fp,pct(m.miss),bar(m.precision,'teal'),pct(m.accuracy),pct(m.f1)],m===union?'selected':'')));
 $('matrix').innerHTML=draw(data.slice(0,5))+`<div class="note">本范围共 ${union.total} 个判断，参照标记 ${union.tp+union.fn} 个。与命中最多的单模型 ${best.name} 比，并集多检出 ${union.tp-best.tp} 个，也多报 ${union.fp-best.fp} 个。将并集收紧到至少两票，可减少 ${union.fp-data[4].fp} 个误报，同时少检出 ${union.tp-data[4].tp} 个。</div>`;
 $('alternatives').innerHTML=draw(data.slice(5))+'<p>两个模型之间的加号表示两者并集。分类组合为本轮探索性对照。</p>';
}
$('scope').onchange=metrics;
$('votechart').innerHTML='<div class="vote-grid">'+s.votes.map(x=>`<div>${x.votes} 票<strong>${x.n} 项</strong><small>参照扣分 ${x.positive} · 未扣 ${x.n-x.positive}</small>${bar(x.n?x.positive/x.n:null)}</div>`).join('')+'</div><p>条形表示各票数组中参照扣分的比例。零票中参照扣分的条目，是三个模型共同漏掉的问题。</p>';
function sidebar(){
 const search=$('search').value.toLowerCase();
 $('query-list').innerHTML=queries.filter(x=>(x.id+x.ticker+x.title+x.query).toLowerCase().includes(search)).map(x=>
 `<button class="query-button" data-id="${x.id}" aria-current="${x===q}"><span>${esc(x.title)}</span><small>${esc(x.ticker)}</small></button>`).join('');
}
const filters={'有分歧或扣分':x=>x.votes||x.ref<1,'三者都漏':x=>!x.votes&&x.ref<1,'并集误报':x=>x.votes&&x.ref===1,'仅一票且参照扣分':x=>x.votes===1&&x.ref<1,'三模型不同分':x=>new Set(x.values.slice(0,3)).size>1,'全部规则':()=>true};
$('filter').innerHTML=options(Object.keys(filters));
function verdicts(){
 const items=r.rows.filter(x=>filters[$('filter').value](x)&&($('category').value==='所有类别'||x.category===$('category').value));
 $('verdictTitle').textContent=label(r)+' 逐项判分 · '+items.length+' / '+r.rows.length;
 $('verdicts').innerHTML=items.map(x=>{
  const mark=(name,v)=>`<span class="mark ${v<1?'loss':''}">${name}　${v}</span>`;
  const flag=!x.votes&&x.ref<1?'三者都漏':x.votes&&x.ref===1?'并集误报':x.votes===1?'单票命中':x.votes+' 票';
  return `<article class="item" id="rubric-${x.id}"><b>${esc(x.category)}　R${String(x.id).padStart(2,'0')} · ${flag}</b><h3>${esc(x.term)}</h3>
  ${s.policies.slice(0,5).map((name,i)=>mark(name,x.values[i])).join('')}${mark('参照',x.ref)}
  ${x.reasons.map((v,i)=>v?`<p><b>${models[i]}</b>　${esc(v)}</p>`:'').join('')}
  <p class="ref"><b>上轮复核</b>　${esc(x.note)}</p></article>`;
 }).join('')||'<p>当前筛选没有对应条目。</p>';
}
function evidence(){
 $('evidence').innerHTML=`<div class="section-head"><h2>取证记录 · ${label(r)}</h2><select id="shots" aria-label="选择截图">${options(Object.keys(r.shots))}</select></div>
 <p>${r.links.map((p,i)=>`<a href="${esc(p)}" target="_blank" rel="noopener">打开原始网页 ${i+1}</a>`).join('')}<a href="../../agent/dashboard/index.html?run=${r.id}#comparison">查看上轮判分</a></p>
 <a id="full" target="_blank" rel="noopener"><img id="shot" alt="判分截图"></a>
 ${r.checks.map((m,i)=>`<details><summary>${models[i]} · ${m.plans.length} 轮 · ${m.tools.length} 次调用</summary>
 ${m.plans.map(v=>'<p>'+esc(v)+'</p>').join('')}
 ${m.tools.map(x=>'<p>'+(x.failed?'未命中　':'')+esc(JSON.stringify(x.call))+'</p>').join('')}
 <a href="../${models[i]}/${r.id}/verdict.json">查看原始回执</a></details>`).join('')}`;
 $('shots').onchange=()=>$('full').href=$('shot').src=r.shots[$('shots').value];
 $('shots').onchange();
}
function generation(){
 const objective=r.rows.filter(x=>!x.visual).length;
 const mapped=q.mapping.filter(ids=>ids.length).length;
 const combined=q.mapping.filter(ids=>ids.length>1).length;
 const steps=[
  ['拆解题面',`提取标的、时间范围、价格口径和交付要求，得到 ${q.atomic.length} 条客观原子规则。排除来源与检索路径查验。`],
  ['合并同类字段',`共 ${combined} 组由多条规则合并。相同悬停位置或逐日明细的字段一起验收，独立计算和操作分开判分。共 ${mapped} 条可追溯到原子规则。`],
  ['对照专项质检',`匹配 ${q.methods.length} 项检查，细化验收条件。另有 ${objective-mapped} 条客观项没有原子规则映射。脚本命中仅提供核查线索。`],
  ['加入视觉规则',`共 ${objective} 条客观项（0 或 1 分）和 ${r.rows.length-objective} 条视觉项（0、0.5 或 1 分）。同题 ${q.runs.length} 份产物和三个模型共用这套规则。`]
 ];
 const lines=r.rows.map((x,i)=>{
  const ids=q.mapping[i]||[];
  const source=x.visual?'通用视觉规则':ids.length?ids.map(id=>'A'+id+' · '+esc(q.atomic[id-1])).join('<br>'):'补充项 · 无原子规则映射';
  return tr([`<button class="choose" data-rule="${x.id}">R${String(x.id).padStart(2,'0')} ↗</button>`,esc(x.category),source,esc(x.term)]);
 });
 $('generation').innerHTML=`<div class="section-head"><h2>Rubrics 生成管线</h2><small>${esc(q.title)} · ${r.rows.length} 条</small></div>
 ${window.loopPanel.flow(steps)}
 <details><summary>查看原始 Query 与逐条合成对照</summary>
 <p class="original">${esc(q.query)}</p>
 <p>点击规则编号，查看当前所选产物的三模型判分。跳转时会清除判分筛选。</p>
 ${table(['编号','类别','合并前的原子规则或补充方式','最终验收条件'],lines)}</details>
 <details><summary>查看本题匹配的质检方法</summary><p>${q.methods.map(esc).join(' · ')}</p></details>`;
}
$('generation').onclick=e=>{
 const b=e.target.closest('[data-rule]');if(!b)return;
 $('filter').value='全部规则';$('category').selectedIndex=0;verdicts();
 $('rubric-'+b.dataset.rule).scrollIntoView({block:'center'});
};
function detail(reset){
 if(reset)generation();
 sidebar();
 $('cases').innerHTML=`<h2>${esc(q.title)} <small>${esc(q.ticker)}</small></h2>
 <details><summary>查看原始 Query</summary><p>${esc(q.query)}</p></details>
 ${table(['产物',...models,'并集分','两票分','参照分','并集漏筛','并集误报'],q.runs.map(a=>tr([`<button class="choose" aria-pressed="${a===r}">${label(a)}</button>`,...a.scores.slice(0,5).map(score),score(a.ref),a.rows.filter(filters['三者都漏']).length,a.rows.filter(filters['并集误报']).length],a===r?'selected':'','data-run="'+a.id+'"')))}
 <p>分数按各条得分等权平均后换算成百分制。点击一行查看具体扣分和证据。</p>`;
 if(reset)$('category').innerHTML=options(['所有类别',...new Set(r.rows.map(x=>x.category))]);
 verdicts();evidence();
}
$('search').oninput=sidebar;
$('category').onchange=$('filter').onchange=verdicts;
$('query-list').onclick=e=>{
 const b=e.target.closest('[data-id]');if(!b)return;
 const rect=$('generation').getBoundingClientRect();
 const target=rect.top<innerHeight/2&&rect.bottom>100?'generation':'cases';
 q=queries.find(x=>x.id===b.dataset.id);r=q.runs[0];detail(true);$(target).scrollIntoView();
};
$('cases').onclick=e=>{
 const b=e.target.closest('[data-run]');if(!b)return;
 r=q.runs.find(x=>x.id===b.dataset.run);detail(false);
};
function queue(){
 const select=[x=>x.votes===1,filters['三者都漏'],x=>x.votes===3&&x.ref===1,filters['并集误报']][$('chooseQueue').selectedIndex];
 const cols=queries.flatMap(q=>q.runs.flatMap(r=>r.rows.filter(select).map(x=>tr([
   `<button class="choose" data-review="${r.id}" data-rule="${x.id}">${esc(q.title)} ${label(r)}</button>`,
   esc(x.category)+' R'+x.id,models.filter((m,i)=>x.values[i]<1).join(' / ')||'无',x.ref,esc(x.reasons.find(Boolean)||x.note)
 ]))));
 $('queue').innerHTML=table(['产物 · '+cols.length+' 项','规则','命中模型','参照分','问题依据'],cols);
}
$('chooseQueue').onchange=queue;
$('queue').onclick=e=>{
 const b=e.target.closest('[data-review]');if(!b)return;
 q=queries.find(q=>q.runs.some(r=>r.id===b.dataset.review));
 r=q.runs.find(r=>r.id===b.dataset.review);
 $('filter').selectedIndex=0;$('search').value='';detail(true);
 $('rubric-'+b.dataset.rule).scrollIntoView({block:'center'});
};
queue();metrics();detail(true);
