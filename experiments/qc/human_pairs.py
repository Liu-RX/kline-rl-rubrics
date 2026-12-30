"""Replay blinded same-query single-page deliveries. Labels joined only in report."""
from .paired_capture import ROOT,read,save
from .capture import capture
from .paired import evidence,api,Services
from .root_review import review,cluster,aggregate
from kline.scoring.visual_pass import grade,VISUAL
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import tempfile,base64,csv,hashlib,json,gzip,sys,shutil,time,os,traceback
from html import escape

HOME=ROOT/'evaluation/v2/qc/pair33'
STORE=ROOT.parent/'kline-originals'
RULES=dict(VISUAL)
RULES['content']='主图是否正常显示，蜡烛、图例与时间范围是否清晰可用。'
RULES['color']='主副图涨跌颜色是否自洽，蜡烛是否缺失或绘制异常。'
def pairs():
    records=list(csv.DictReader((ROOT.parent/'同题视觉差异候选.csv').open(encoding='utf-8-sig')))
    assert len(set(r['query_hash'] for r in records))==len(records)
    return records

def prepare():
    files=dict(json.loads(l) for l in (STORE/'index.jsonl').open())
    inv={r['id']:r for r in csv.DictReader((ROOT.parent/'inventory.csv').open())}
    paths={}
    for p in pairs():
        for field in ('pass_id','fail_id'):
            k=p[field]; row=inv[k]
            assert row['query_hash']==p['query_hash']
            dest=HOME/json.loads(row['html_paths'])[0]
            assert dest.resolve().is_relative_to(HOME.resolve())
            if k in files:
                name,parts,_,deps,sha=files[k][0]
                assert not deps and dest.name==Path(name).name
                raw=b''.join(gzip.decompress(base64.b64decode((STORE/(h+'.js')).read_bytes().split(b'"')[3])) for h in parts)
                assert hashlib.sha256(raw).hexdigest()==sha
                dest.parent.mkdir(exist_ok=True,parents=True)
                dest.write_bytes(raw)
            paths[k]=str(dest)
    save(HOME/'inputs.json',paths)

def run(job):
    k,query=job
    api.worker.key,api.worker.seq=k,0
    dest=HOME/'results'/(k+'.json')
    if dest.exists():return
    folder=HOME/'evidence'/k
    folder.mkdir(parents=True,exist_ok=True)
    baseline=folder/'primary.json'
    if not baseline.exists():
        with tempfile.TemporaryDirectory(dir=HOME) as tmp:
            base=Path(tmp)
            shutil.copyfile(HOME/'inputs.json',base/'inputs.json')
            for lib in ('echarts.min.js','echarts-5.5.1.min.js'):
                if (HOME.parent/lib).exists():(base/lib).symlink_to(HOME.parent/lib)
            for sweep in (False,True):capture(k,geometry=True,base=base,sweep=sweep)
            tmpdir=base/'geometry'/k
            frames=evidence(tmpdir)
            if not frames or not any(read(tmpdir/'frames.json').values()):raise RuntimeError('no rendered chart')
            for f in frames:
                name=f['result']['image']
                shutil.copyfile(tmpdir/name,folder/name)
            def ask(prompt,payload,pics):
                return api.ask(prompt+' 只评通用视觉质量，题面仅为预览，缺少未要求的量图或交互不扣。narrow为480px，wheel/zoom为缩放，price为悬停。',payload,pics)
            grade(ask,query,RULES,frames,folder,[],len(RULES),baseline)
    d=read(baseline)
    shots={s['id']:s['action'] for s in d['shots']}
    images={i:folder/(s['shot']+'.jpg') for i,s in shots.items()}
    props=[dict(rule=i,ref=r[2],why=r[1],action=shots[r[2]]) for i,r in enumerate(d['rows'],1) if r[0]<1]
    path=folder/'review.json'
    if not path.exists():review(api.ask,query,list(RULES.values()),props,images,path)
    cluster(api.ask,read(path),folder/'groups.json')
    groups=read(folder/'groups.json')['groups']
    save(dest,dict(enhanced=d['score'],reviewed=aggregate(len(RULES),groups,[])['minimum']['score'],groups=groups))

def retry(job):
    for n in range(2):
        try:run(job);return
        except Exception as exc:print('error',job[0],type(exc).__name__,flush=True)
    print('missing',job[0],flush=True)

def report():
    paths=read(HOME/'inputs.json')
    summary={m:[0,0,0] for m in ('enhanced','reviewed')}
    lines=[];done=0
    for p in pairs():
        ids=[p[k] for k in ('pass_id','fail_id')]
        results=[]
        links=[]
        evidence=[]
        for k,label in zip(ids,['通过','未通过']):
            file=HOME/'results'/(k+'.json')
            d=read(file) if file.exists() else None
            results.append(d)
            if d is not None:
                done+=1
                folder=HOME/'evidence'/k
                primary=read(folder/'primary.json')
                frames={s['id']:s['action']['shot'] for s in primary['shots']}
                def show(ref,why):
                    shot=frames[ref]
                    url=escape(os.path.relpath(folder/(shot+'.jpg'),HOME))
                    return f'<li><a href="{url}" target="_blank" rel="noopener">{escape(shot)}</a>　{escape(why)}</li>'
                left=''.join(show(r[2],r[1]) for r in primary['rows'] if r[0]<1)
                right=''.join(show(g['ref'],g['why']) for g in d['groups'])
                evidence.append(f'<details><summary>{label}页判分证据</summary>初判<ul>{left or "无扣分"}</ul>复核<ul>{right or "无扣分"}</ul></details>')
                links.append(f'<a target="_blank" rel="noopener" href="{escape(os.path.relpath(paths[k],HOME))}">{label}</a>')
            else:links.append(label+'（等待）')
        a,b=results
        cols=''
        for m in summary:
            if a and b:summary[m][0 if a[m]>b[m] else 1 if a[m]==b[m] else 2]+=1
            vals=' / '.join(f'{x[m]:.1%}' if x else '—' for x in results)
            cols+=f'<td>{vals}</td>'
        lines.append(f'<tr><td>{escape(p["题面预览"])}{"".join(evidence)}</td><td>{"　".join(links)}</td>{cols}</tr>')
    save(HOME/'metrics.json',summary)
    totals=''.join(f'<p>{title}　通过页更高 {s[0]}　并列 {s[1]}　未通过页更高 {s[2]}</p>' for title,s in zip(('增强','复核'),summary.values()))
    stamp=time.strftime('%Y-%m-%d %H:%M:%S')
    text=f"""<!doctype html><meta charset="utf-8"><title>人工同题对照</title><style>body{{font:16px system-ui;margin:5%;color:#163350}}td{{padding:12px;border-bottom:1px solid #ddd}}td:not(:first-child){{white-space:nowrap}}h2,summary{{color:#036e76}}summary{{cursor:pointer}}</style>
    <h1>人工同题对照 · 通用视觉质量</h1><h2>已评 {done} / {len(paths)} 份　已配对 {sum(summary['reviewed'])} / {len(lines)} 组</h2>
    最近汇总 {stamp}。重新打开页面可查看更新。未配齐的两侧不进入统计。每组按人工通过页、未通过页顺序显示分数。{totals}
    <table><tr><th>题面预览</th><th>产物</th><th>增强</th><th>复核</th></tr>{"".join(lines)}</table>"""
    tmp=HOME/f'index-{os.getpid()}.tmp'
    tmp.write_text(text)
    tmp.replace(HOME/'index.html')

if __name__=='__main__':
    api.model='gemini-3.8-flash'
    api.home=HOME
    cfg=dict(x.strip().split('=',1) for x in (ROOT.parent/'model_config').read_text().splitlines() if x.startswith('model_'))
    api.client=Services(cfg['model_url'].rstrip('/'),cfg['model_key'],'','')
    prepare()
    paths=read(HOME/'inputs.json')
    jobs=[(p[f],p['题面预览']) for p in pairs() for f in ('pass_id','fail_id') if Path(paths[p[f]]).is_file()]
    with ThreadPoolExecutor(3) as pool:list(pool.map(retry,jobs))
    report()
