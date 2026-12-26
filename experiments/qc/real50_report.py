"""Join only after freezing outputs. Reference annotations are never evaluator inputs."""
from .real50 import *
from html import escape
from collections import Counter

def report():
    gold=read(OUT/'gold.json')
    pages=read(OUT/'pages.json')
    labels=read(Path(__file__).with_name('real50_reference.json'))
    assert len(pages)==len(set(x['hash'] for x in gold.values()))==len(set(x['sha'] for x in gold.values()))==50
    prior_ids={v['id'] for v in read(HOME.parent/'held.json')}
    items=[]
    for k,p in pages.items():
        assert sha(Path(p['path']).read_bytes())==gold[k]['sha']
        result=read(OUT/'impact'/k/'result.json')
        groups=read(OUT/'eight'/k/'review.json')['groups']
        losses=[g for g in groups if g['value']<1]
        overlay=read(OUT/'overlay_review'/(k+'.json'))['issues'][0]
        audit=read(OUT/'audit'/(k+'.json'))['issues']
        refs=[]
        if k in labels['core']:refs.append(dict(code=labels['core'][k][0],issue=labels['core'][k][1],level='S0'))
        if k in labels['overlay']:refs.append(dict(code='overlay',issue=labels['overlay'][k],level='S1'))
        for r in refs:
            r['hit']=any(a['code']==r['code'] and a['level']==r['level'] for a in result['findings'])
        shots={n:'instrumented/'+k+'/'+n+'.jpg' for n in 'initial priceL priceR volL volR hover right volume drag panRest wheel2 wheel6 bottom narrow'.split()}
        shots.update({n:'stress/'+k+'/'+n+'.jpg' for n in ('before','zoom5','zoom10')})
        shots.update({'取证 '+n[:-4]:'impact/'+k+'/'+n for n in result['evidence']})
        for g in losses:shots['E'+str(g['ref'])]=f"eight/{k}/E{g['ref']}.jpg"
        shots={n:path for n,path in shots.items() if (OUT/path).is_file()}
        status='漏检' if any(not a['hit'] for a in refs) else '命中' if refs else '仅专项报出' if result['findings'] else '无确认重项'
        items.append(dict(k=k,prior=gold[k]['id'] in prior_ids,q=p['query'],orig=os.path.relpath(p['path'],OUT),notes=list(gold[k]['notes'].values()),refs=refs,
            result=result,groups=losses,overlay=overlay,audit=audit,shots=shots,status=status,
            boundary=labels['boundary'].get(k,''),comment=labels['comment'].get(k,'')))
    items.sort(key=lambda x:(not any(r['level']=='S0' for r in x['refs']),['漏检','命中','仅专项报出','无确认重项'].index(x['status']),x['k']))
    totals={}
    for level in ('S0','S1'):
        targets=[r for x in items for r in x['refs'] if r['level']==level]
        totals[level]=[sum(r['hit'] for r in targets),len(targets)]
    assert sum(x['prior'] for x in items)==5
    strict=[r for x in items if not x['prior'] for r in x['refs']]
    totals['strict']=[sum(r['hit'] for r in strict),len(strict)]
    model=[x for x in items if x['overlay']['level']=='S1']
    totals['model']=[sum(any(f['code']=='overlay' for f in x['result']['findings']) for x in model),len(model)]
    totals['alerts']=sum(len(x['result']['findings']) for x in items)
    totals['pages']=sum(bool(x['result']['findings']) for x in items)
    print(totals,Counter(x['status'] for x in items))
    save(OUT/'summary.json',totals)
    save(OUT/'items.json',items)
    (OUT/'index.html').write_text(HTML.replace('DATAHERE',json.dumps([items,totals],ensure_ascii=False).replace('<',r'\u003c')))
HTML="""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>真实交付 · 50 页盲测</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f1f4f5;color:#172f40;font:15px/1.62 system-ui}header{background:#113342;color:white;padding:18px 3vw}h1{font-size:23px}h1,h2,p{margin:5px 0}header span{display:inline-block;padding:4px 26px 4px 0;font-size:19px}header p{color:#d6e7ec;font-size:14px}main{display:grid;grid-template-columns:300px minmax(0,1fr);gap:16px;padding:18px 2vw}
aside,article{background:white;padding:15px;border-radius:10px}aside{position:sticky;top:4px;height:91vh;overflow:auto}button,select,input{border:1px solid #d5e3e6;background:white;border-radius:6px;font:inherit;color:#166968;padding:6px;cursor:pointer}input{width:100%;margin:8px 0}aside button{width:100%;margin-top:6px;text-align:left;color:#254554}.active,button:hover{background:#dbf3ef}nav button{margin:3px}a{color:#146967;margin-right:10px}img{width:100%}iframe{height:78vh;width:100%;border:1px solid #ddd}summary{cursor:pointer;color:#106365}details{padding:7px 0}b{color:#af4525}section{background:#f5f9fa;padding:10px;margin:9px 0;border-left:3px solid #317b80}small{color:#57707f}pre{white-space:pre-wrap;overflow-wrap:anywhere}
@media(max-width:780px){main{display:block}aside{position:static;height:32vh}}
</style>
<header><h1>真实交付盲测 · 50 份人工退回的 K 线网页</h1><div id="stats"></div>
<p>按具体问题和等级匹配。S0 源于人工意见复现，S1 来自独立浮窗盲审。分母只含已确认目标。页面含其他问题时，扣分不抵漏检。</p>
<p>八类质检单独回放，专项只留证据。未跑整套 Reward。桌面 1440 px，嵌入窗口可能触发响应式布局。</p></header>
<main><aside><select id="filter"><option>全部</option><option>漏检</option><option>命中</option><option>仅专项报出</option><option>无确认重项</option><option>边界样本</option></select><input id="search" placeholder="搜索题面或编号"><div id="list"></div></aside><article id="view"></article></main>
<script>
const [items,t]=DATAHERE,$=id=>document.getElementById(id),esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
$('stats').innerHTML=['S0 命中 '+t.S0.join('/'),'S1 命中 '+t.S1.join('/'),'专项报出 '+t.alerts+' 项 / '+t.pages+' 页','剔除旧备注后 '+t.strict.join('/'),'另以模型浮窗盲审为参照 '+t.model.join('/')].map(s=>'<span>'+s+'</span>').join('');
function refresh(){
 const a=items.filter(x=>(!$('filter').selectedIndex||$('filter').value===x.status||$('filter').value==='边界样本'&&x.boundary)&&(x.q+x.k).includes($('search').value));
 $('list').innerHTML=a.map(x=>'<button id="b'+x.k+'"><small>'+x.k+' · '+x.status+' '+x.refs.map(r=>r.level).join(' ')+'</small><br>'+esc(x.q.slice(0,33))+'…</button>').join('');
 a.forEach(x=>$('b'+x.k).onclick=()=>show(x));if(a.length)show(a[0]);else $('view').textContent='无匹配结果';
}
function show(x){
 document.querySelectorAll('aside button').forEach(b=>b.classList.toggle('active',b.id==='b'+x.k));
 const lines=a=>a.map(s=>'<p>'+esc(s)+'</p>').join('');
 $('view').innerHTML='<small>'+x.k+(x.prior?' · 旧备注，首次实测':' · 首次实测')+'</small><p>'+esc(x.q)+'</p><section><strong>独立复核</strong>'+
 (x.refs.map(r=>'<p><b>'+r.level+' '+(r.hit?'命中':'漏检')+'</b>　'+esc(r.issue)+'</p>').join('')||'　未列入确认严重问题')+lines([x.boundary,x.comment].filter(Boolean))+
 '<strong>冻结专项</strong>'+ (lines(x.result.findings.map(f=>f.level+'　'+f.why))||'　未报出')+'</section>'+
 '<strong>人工原始备注</strong>'+lines(x.notes)+'<details><summary>八类视觉检查保留的判罚（'+x.groups.length+'）</summary>'+lines(x.groups.map(g=>'E'+g.ref+' · 单项得分 '+g.value+'　'+g.why))+'</details>'+
 '<details><summary>辅助模型意见与取证覆盖（未经裁决）</summary>'+lines([x.overlay,...x.audit].map(f=>f.level+' '+f.issue+' '+f.why))+'<pre>'+esc(JSON.stringify(x.result.coverage,null,2))+'</pre></details>'+
 '<a target="_blank" rel="noopener" id="orig">打开原产物 ↗</a><a target="_blank" href="impact/'+x.k+'/result.json">专项记录</a><a target="_blank" href="eight/'+x.k+'/review.json">八类复核</a><nav></nav><img id="pic"><details><summary>在本页操作原产物</summary><iframe sandbox="allow-scripts"></iframe></details>';
 $('orig').href=x.orig;document.querySelector('iframe').src=x.orig;
 const names={initial:'初始',priceL:'主图左',priceR:'主图右',volL:'量区左',volR:'量区右',drag:'拖动',panRest:'释放',wheel2:'放大',wheel6:'缩小',bottom:'下沿',narrow:'窄屏',before:'压力测试前',zoom5:'滚轮 5 次',zoom10:'滚轮 10 次'};
 const buttons={};for(const [n,path] of Object.entries(x.shots)){let b=document.createElement('button');buttons[n]=b;b.textContent=names[n]||n;b.onclick=()=>{$('pic').src=path;Object.values(buttons).forEach(t=>t.classList.toggle('active',b===t))};document.querySelector('nav').append(b)}
 const pref={brush:'panRest',empty:'zoom10',overlay:'priceL'}[x.refs[0]?.code];
 (buttons[pref]||buttons['取证 peak']||buttons.initial).click()
}
$('filter').onchange=$('search').oninput=refresh;refresh()
</script>"""
if __name__=='__main__':report()
