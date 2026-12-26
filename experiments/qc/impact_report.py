"""Join labels only after browser runs. Differentiate factual target from severity."""
from experiments.qc.impact_replay import DEST, HOME, OUT, inputs, read, save, EXTRA
from pathlib import Path
import json, os

# Gold targets for reporting, never used to select actions or scores.
TARGETS={'浮窗占据半幅图':'overlay','鼠标无法拖选':'brush','原件 · 弹框跨区间残留':'event',
         '量柱相对日期错一日':'alignment','平移仅单向有效':'pan','原件 · 连续左拖空白':'pan',
         '复权方向反转':'ohlc','变更日错用前一日因子':'ohlc','最大回撤偏差 5 个百分点':'drawdown',
         '收益率起始日错位':'return','MA5 窗口提前一天':'ma5','最高价日期晚一天':'high_date','股数缩小 100 倍':'shares'}


def build():
    folder=DEST/'board'
    folder.mkdir(exist_ok=True)
    archive={x['id']:x for x in read(OUT/'board/items.json')}
    blind=read(HOME/'impact_holdout/labels.json')
    rows=[]
    for k,p in inputs().items():
        r=read(DEST/k/'r.json')
        assert 'error' not in r, (k,r['error'])
        if k in archive:
            a=archive[k]
            group,name,truth,title=a['suite'],a['name'],a['level'],a['title']
            target=TARGETS.get(title,a['kind'])
            if target=='value':
                target='low' if '最低' in p['query'] else 'high'
            prev=a['scores'][2]
        elif k in blind:
            group,name,truth,title='独立对照','模拟日 K',blind[k]['level'],blind[k]['desc']
            target='overlay' if '量柱' in title else 'pan'
            prev=None
        else:
            group,name,truth,title='用户复核',['光大证券','保利置业','川能动力'][EXTRA.index(k)],'S1','浮窗遮挡多根图柱'
            target,prev='overlay',None
            if name=='川能动力':
                title,target='展开列表遮住价格轴','axis'
        found=r['findings']
        hit=any(f['level']==truth and f['code']==target for f in found)
        status=('命中' if hit else '漏检或错级') if truth in ['S0','S1'] else ('另查' if found else '无重判')
        if group=='历史':
            status='重复页'
        rows.append(dict(k=k,group=group,name=name,title=title,truth=truth,status=status,prev=prev,
                         query=p['query'],page=os.path.relpath(p['path'],folder),r=r))
    order=['C1','独立对照','用户复核','C2','测试','调试','历史']
    rows.sort(key=lambda x:(order.index(x['group']),x['name'],x['truth']))
    save(folder/'rows.json',rows)
    data=json.dumps(rows,ensure_ascii=False).replace('<',r'\u003c')
    (folder/'index.html').write_text(HTML.replace('ROWS_HERE',data))
    from collections import Counter
    print(Counter((x['group'],x['status']) for x in rows))
    print([(x['name'],x['title']) for x in rows if x['status'] in ('另查','漏检或错级')])


HTML="""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>K 线 · 严重缺陷复查</title><style>
*{box-sizing:border-box}body{margin:0;background:#f3f5f7;color:#182e3e;font:15px/1.6 system-ui}
header{background:#112f3e;color:white;padding:22px 3vw}h1,h2,p{margin:5px 0}h1{font-size:25px}header p{color:#c7dbe2}
main{display:grid;grid-template-columns:340px minmax(0,1fr);gap:18px;padding:18px 2vw}
aside,article{background:white;border-radius:12px;padding:16px;min-width:0}aside{max-height:89vh;overflow:auto;position:sticky;top:4px}
button,select,a{font:inherit;color:#086867;cursor:pointer}button,select{border:1px solid #dae4e7;padding:7px;border-radius:6px;background:white}
button:hover,.active{background:#e2f2f1;color:#004a48}.item{display:block;text-align:left;width:100%;margin-top:7px;padding:10px}
small{color:#536a7b}b{color:#a13920}section{background:#f7f9fa;padding:12px;margin:12px 0;border-left:4px solid #358881}
img{max-width:100%;border:1px solid #cad4db}iframe{width:100%;height:76vh;border:1px solid #dce3e5}
summary{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere}nav button{margin:4px}a{margin-right:12px}
@media(max-width:800px){main{display:block}aside{max-height:34vh;position:static;margin-bottom:12px}}
</style><header><h1>严重缺陷复查　/　K 线交付</h1>
<p id="stats"></p><p>本轮独立取证，沿用上轮 A2 原分。S0 核心失败 · S1 关键受损 · S2 局部 · S3 风格或轻微。未触发不保证无缺陷。</p>
</header><main><aside><select id="scope"></select> <select id="filter"><option>全部</option><option>S0</option><option>S1</option><option>无重判</option><option>另查</option><option>漏检或错级</option></select><div id="list"></div></aside>
<article id="detail"></article></main><script>
const rows=ROWS_HERE,$=id=>document.getElementById(id),esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const groups=[...new Set(rows.map(r=>r.group))];
$('scope').innerHTML=['所有分组',...groups].map(g=>'<option>'+g+'</option>').join('');
$('stats').textContent=groups.slice(0,-1).map(g=>{const a=rows.filter(r=>r.group===g&&['S0','S1'].includes(r.truth));return g+' 命中 '+a.filter(r=>r.status==='命中').length+'/'+a.length}).join('　');
function refresh(){
 const sub=rows.filter(x=>(!$('scope').selectedIndex||x.group===$('scope').value)&&(!$('filter').selectedIndex||[x.truth,x.status].includes($('filter').value)));
 $('list').innerHTML=sub.map(x=>'<button class="item" id="i'+x.k+'"><small>'+x.group+'　预期 '+x.truth+'　'+x.status+'</small><br>'+esc(x.name)+' · '+esc(x.title)+'</button>').join('');
 for(const x of sub)$('i'+x.k).onclick=()=>show(x);
 if(sub.length)show(sub[0]);else $('detail').textContent='此分组没有符合条件的记录';
}
function show(x){
 document.querySelectorAll('.item').forEach(b=>b.classList.toggle('active',b.id==='i'+x.k));
 const r=x.r,base='../'+x.k+'/',f=r.findings;
 $('detail').innerHTML='<small>'+x.group+' / '+x.k+'　上轮 A2 '+(x.prev??'未评')+'　·　本轮未改正式分</small><h2>'+esc(x.name)+' · '+esc(x.title)+'</h2>'+
 '<details><summary>原始任务</summary>'+esc(x.query)+'</details><section>'+
 (f.map(a=>'<p><b>'+a.level+'</b>　'+esc(a.why)+'</p>').join('')||'没有触发本轮严重项')+
 (r.trace.length?'<p>连续操作区间</p>'+r.trace.map(a=>esc(a.join(' — '))).join(' → '):'')+
 (r.reconciliation?'<p>已核对 '+r.reconciliation.checked+' 日 OHLC。相同价格错误引起的多个指标偏差需合并复核。</p>':'')+
 '</section><a target="_blank" rel="noopener" id="orig">打开原产物 ↗</a><a href="'+base+'r.json" target="_blank">原始记录</a><a href="../../abc01/board/index.html" target="_blank">上轮扣分</a>'+
 '<nav></nav><img id="pic"><details><summary>测量详情</summary><pre>'+esc(JSON.stringify(r,null,2))+'</pre></details><h3>交互产物</h3><iframe sandbox="allow-scripts"></iframe>';
 $('orig').href=x.page;document.querySelector('iframe').src=x.page;
 const names={start:'初始',peak:'最重遮挡',panel:'打开列表',hover40:'主图悬停',hover82:'量柱悬停',brush:'拖选',event:'事件',switch:'切换后',zoom:'放大',end0:'向右拖',end1:'向左拖',end2:'往返',empty:'空白'};
 for(const file of r.evidence){const b=document.createElement('button');b.textContent=names[file.split('.')[0]]||file;b.onclick=()=>{$('pic').src=base+file;document.querySelectorAll('nav button').forEach(n=>n.classList.toggle('active',n===b))};document.querySelector('nav').append(b)}
 const pref={overlay:'peak',axis:'panel',pan:r.evidence.includes('empty.jpg')?'empty':'end1',brush:'brush',event:'switch'}[f[0]?.code]||'start';
 document.querySelectorAll('nav button')[Math.max(0,r.evidence.indexOf(pref+'.jpg'))]?.click();
}
$('scope').onchange=$('filter').onchange=refresh;refresh()
</script>"""
if __name__=='__main__':
    build()
