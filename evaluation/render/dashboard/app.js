const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const pct=r=>(r.score*100).toFixed(2)
const name=r=>r.title+' '+r.id.slice(-3).toUpperCase()
const grid=rows=>'<table>'+rows.map(row=>'<tr>'+row.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</table>'
function show(i){
 const r=data[i]
 document.querySelector('nav').innerHTML='<h3>5 题 · 25 份产物</h3><small>● 重点对照　右侧为原分</small>'+data.map((x,j)=>'<button class="'+(i===j?'on':'')+'" onclick="show('+j+')"><b>'+pct(x)+'</b>'+(x.note?'● ':'')+name(x)+'</button>').join('')
 document.querySelector('article').innerHTML=`<section><b>管线首评　${pct(r)} / 100</b><h2>${name(r)}</h2>
 <small>盲评结果单列，未参与首评。最后两项按视觉三档判定。</small>
 <details><summary>查看题面</summary>${esc(r.task)}</details>
 <a href="${r.link}" target="_blank" rel="noopener">原始产物</a>　<a href="../proof/${r.id}.json">行情与交互</a>　<a href="../calls/${r.id}.json">模型选读文件</a>　<a href="../draw/${r.id}.json">绘制记录</a>
 </section><section><h3>独立 Codex 盲评</h3>${esc(r.blind)}${r.note?'<p class="alert">'+esc(r.note)+'</p>':''}</section>
 <section><h3>蜡烛坐标核对</h3><small>按交易日序排列，坐标为绘图像素。对照上下影线端点和实体上下界，不含颜色与遮挡。</small>
 ${Object.entries(r.plots).map(([k,p])=>'<details><summary>'+esc(k)+'　'+p.status+'　'+(p.checked||0)+' 根</summary>'+grid([['日期','中心 X','绘制 Y','复算 Y','最大偏差','颜色'],...(p.rows||[]).map(x=>[x.day,x.x.toFixed(1),x.observed.map(v=>v.toFixed(1)).join(' / '),x.expected.map(v=>v.toFixed(1)).join(' / '),Math.max(...x.error),x.color])])+'</details>').join('')}</section>
 <section><a href="../shots/${r.id}.png" target="_blank"><img src="../shots/${r.id}.png"></a></section>
 <section><h3>Rubrics 与首评证据</h3>${grid(r.rows.map(([v,e],j)=>['R'+(j+1),r.rules[j],v,e]))}</section>`
 window.scrollTo(0,0)
}
show(5)
