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
$('baseline').textContent=`全调试集共 ${queries.length} 道题、${s.products} 份产物、${s.metrics["全部条目"][3].total} 个逐项判断。参照来自上轮结合 Codex 盲评的复核终判，仅用于事后对照。误报表示模型扣分而参照未扣，参照本身也可能漏判。`;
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
 <a href="../${models[i]}/${r.id}/verdict.json">查看原始回执</a></details>`).join('')}<p><a href="#metrics">继续查看全调试集检出表现 ↓</a></p>`;
 $('shots').onchange=()=>$('full').href=$('shot').src=r.shots[$('shots').value];
 $('shots').onchange();
}
function stages(rows){
 return window.loopPanel.flow(rows.map(([title,input,action,output])=>[title,
  [['输入',input],['处理',action],['输出',output]].map(([k,v])=>`<span class="phase"><em>${k}</em>${esc(v)}</span>`).join('')]));
}
function promptPanel(){
 const p=window.TRIO.prompts;
 const rounds=[
  ['第 1 次请求 · 选择工具',p.first,'首次请求必须提交取证目标和工具调用。'],
  ['第 2 次请求 · 提交评分或追加取证',p.second,'收到首轮结果后，证据足够就直接评分，有冲突可再取证一次。'],
  ['第 3 次请求 · 仅提交评分',p.final,'完成两轮取证后进入终判。若此前已有成功取证，从第 4 次请求起也强制收尾。{objectiveCount} 运行时替换为本题客观项数。'],
  ['异常分支 · 工具全部失败',p.failed,'尚无成功结果时使用。仍受两轮上限约束，无法取得有效证据则本次评测失败。'],
  ['异常分支 · 空响应后追加',p.empty,'已有取证轮次且上次返回空内容时，将这句话追加到当轮系统提示词末尾。']
 ];
 const payload={
  query:'题面',criteria:'编号 → 规则文本',count:'总条数',objectiveCount:'客观项数',
  files:'工作目录索引',delivery:'交付文件清单',verify:'自动核验结果',signals:'候选疑点',
  operations:'操作记录与初始页面文本',overlaps:'默认视图遮挡线索',imageKey:'截图名称说明',
  history:'累计工具调用与返回值，初始为空数组',plans:'累计取证目标，初始为空数组',
  round:'已执行取证轮数 + 1',retry:'仅重试时可能附带的错误提示'
 };
 return `<div class="templates"><h3>各轮 Prompt 模板</h3>
 <details><summary>每轮共用的用户消息 · JSON 字段与图片</summary>
 <p>下方用字段说明代替实际数据。每次发送最新 JSON，随后附默认图、主图、窄屏图、适用的局部截图和最近最多 3 张工具截图。</p>
 <pre>${esc(JSON.stringify(payload,null,2))}</pre></details>
 ${rounds.map(([title,text,note])=>`<details><summary>${title}</summary><p>${esc(note)}</p><pre>${esc(text)}</pre></details>`).join('')}</div>`;
}
$('agent').innerHTML=`<div class="section-head"><h2>02　评测 Agent 如何判分</h2><small>${Object.values(s.models).map(esc).join(' · ')}</small></div>
 ${stages([
  ['准备证据','题面、编号规则、当前产物和只读工作目录。','Harness 整理文件索引、行情核验结果、交互记录、默认图、主图、窄屏与局部截图。','三个模型收到相同初始证据，彼此看不到判分，也看不到历史参照。'],
  ['自主取证','初始证据和脚本提示的疑点。','每个模型首轮自选 1 至 4 次工具调用。可读文件、复算行情、回放操作或在浏览器悬停、缩放、下载。有冲突时可再查一轮。','该模型取得的读数、截图与工具记录。脚本命中只提供线索。'],
  ['逐条判分','编号规则与该模型收集的证据。','核对实际交付和交互结果，亲看截图。客观项判 0 或 1。视觉严重受阻判 0，局部受影响判 0.5，无明显影响判 1。','每个模型提交一份逐条分数，所有扣分项附读数、位置或工具证据。'],
  ['汇总与对照','三份通过格式和分值校验的判分。','程序按同一产物和规则编号对齐。并集取最低分，两票取中位数。各列逐条等权平均后乘 100。','三份独立总分与组合分。低于 1 的条目记为告警，再与历史参照比较检出表现。']
 ])}
 <p>三个模型各自完成前三步。模型自选核查目标、工具和参数，Harness 执行调用。每轮最多 4 次，最多 2 轮，至少 1 次调用成功才能提交有效判分。</p>
 <p>正常需要 2 或 3 次模型请求，最后一次用于提交评分。每次评测含重试最多请求 8 次，重试不会增加取证轮数。</p>
 ${promptPanel()}`;
function generation(){
 const objective=r.rows.filter(x=>!x.visual).length;
 const mapped=q.mapping.filter(ids=>ids.length).length;
 const combined=q.mapping.filter(ids=>ids.length>1).length;
 const steps=[
  ['拆解题面','原始 Query 中的任务要求。','提取标的、时间窗、价格口径、计算、交互和交付要求，排除来源及检索路径查验。',`${q.atomic.length} 条可单独核验的客观原子规则。`],
  ['合并同类字段','原子规则及其对应的展示位置。','同一浮窗或逐日明细中的开高低收和成交量合并验收。不同计算或操作分开判分。',`${mapped} 条可追溯到原子规则的条件，其中 ${combined} 条合并了多项要求。`],
  ['补充专项质检','合并后的条件、题面与质检规则库。',`匹配 ${q.methods.length} 项质检方法，补充量价核对、悬停及操作后的验收条件。`,`${objective} 条客观规则，其中 ${objective-mapped} 条没有原子规则映射。`],
  ['编排最终规则','客观规则与通用视觉检查清单。','加入蜡烛遮挡、文字辨读、窄屏和操作后可读性等检查，按类别标记并统一编号。',`${objective} 条客观项和 ${r.rows.length-objective} 条视觉项。同题 ${q.runs.length} 份产物共用 ${r.rows.length} 条规则。`]
 ];
 $('generation').innerHTML=`<div class="section-head"><h2>01　Rubrics 生成管线</h2><small>${esc(q.title)} · ${esc(q.ticker)}</small></div>
 ${stages(steps)}
 <details><summary>查看本题匹配的质检方法</summary><p>${q.methods.map(esc).join(' · ')}</p></details>`;
}
function caseRules(){
 const opened=$('rules').querySelector('details')?.open;
 const lines=r.rows.map((x,i)=>{
  const ids=q.mapping[i]||[];
  const source=x.visual?'通用视觉规则':ids.length?ids.map(id=>'A'+id+' · '+esc(q.atomic[id-1])).join('<br>'):'补充项 · 无原子规则映射';
  const mark=v=>v<1?`<strong class="discount">${v}</strong>`:v;
  return tr([`<button class="choose" data-rule="${x.id}">R${String(x.id).padStart(2,'0')} ↗</button>`,esc(x.category),
   `<details><summary>${esc(x.term)}</summary><p>合成依据　${source}</p></details>`,...x.values.slice(0,5).map(mark),mark(x.ref)]);
 });
 $('rules').innerHTML=`<div class="section-head"><h2>03　${esc(q.title)} · ${label(r)} 的规则与判分</h2><small>${r.rows.length} 条 · <a href="#cases">切换产物 ↓</a></small></div>
 <details ${opened?'open':''}><summary>查看原始 Query</summary><p class="original">${esc(q.query)}</p></details>
 <p>展开验收条件可查合成依据。点击编号可清除筛选并跳到判分证据。参照分来自上轮结合 Codex 复核的结果。</p>
 ${table(['编号','类别','最终验收条件',...models,'并集','两票','参照'],lines)}
 <a href="#criteria">查看逐项依据</a>　<a href="#evidence">查看截图与工具调用</a>`;
}
$('rules').onclick=e=>{
 const b=e.target.closest('[data-rule]');if(!b)return;
 $('filter').value='全部规则';$('category').selectedIndex=0;verdicts();
 $('rubric-'+b.dataset.rule).scrollIntoView({block:'center'});
};
function detail(reset){
 if(reset)generation();
 caseRules();
 sidebar();
 $('cases').innerHTML=`<h2>同题产物总分 · ${esc(q.title)} <small>${esc(q.ticker)}</small></h2>
 <a href="#rules">↑ 查看 ${label(r)} 的完整规则与判分</a>
 ${table(['产物',...models,'并集分','两票分','参照分','并集漏筛','并集误报'],q.runs.map(a=>tr([`<button class="choose" aria-pressed="${a===r}">${label(a)}</button>`,...a.scores.slice(0,5).map(score),score(a.ref),a.rows.filter(filters['三者都漏']).length,a.rows.filter(filters['并集误报']).length],a===r?'selected':'','data-run="'+a.id+'"')))}
 <p>分数按各条得分等权平均后换算成百分制。点击一行同步更新上方规则表与下方判分证据。</p>`;
 if(reset)$('category').innerHTML=options(['所有类别',...new Set(r.rows.map(x=>x.category))]);
 verdicts();evidence();
}
$('search').oninput=sidebar;
$('category').onchange=$('filter').onchange=verdicts;
$('query-list').onclick=e=>{
 const b=e.target.closest('[data-id]');if(!b)return;
 const rect=$('generation').getBoundingClientRect();
 const target=rect.top<innerHeight/2&&rect.bottom>100?'generation':'rules';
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
