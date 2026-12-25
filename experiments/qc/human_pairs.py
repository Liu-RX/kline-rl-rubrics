"""Replay blinded same-query single-page deliveries. Labels joined only in report."""
from .paired_capture import ROOT,read,save
from .capture import capture
from .paired import evidence,api,Services
from .root_review import review,cluster,aggregate
from visual_pass import grade,VISUAL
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
    lines=[]
    for p in pairs():
        ids=[p[k] for k in ('pass_id','fail_id')]
        results=[HOME/'results'/(k+'.json') for k in ids]
        if not all(f.exists() for f in results):continue
        a,b=map(read,results)
        cols=''
        for m in summary:
            summary[m][0 if a[m]>b[m] else 1 if a[m]==b[m] else 2]+=1
            cols+=f'<td>{a[m]:.1%} / {b[m]:.1%}</td>'
        links=' '.join(f'<a href="{escape(os.path.relpath(paths[k],HOME))}">{label}</a>' for k,label in zip(ids,['通过','未通过']))
        lines.append(f'<tr><td>{escape(p["题面预览"])}</td><td>{links}</td>{cols}</tr>')
    save(HOME/'metrics.json',summary)
    (HOME/'index.html').write_text('<meta charset="utf-8"><style>body{font:16px system-ui;margin:5%}td{padding:12px;border-bottom:1px solid #ddd}</style><h1>人工同题对照</h1>仅比较视觉，分数为通过页 / 未通过页。统计按正向、并列、逆向排列。'+escape(str(summary))+'<table><tr><th>题面</th><th>产物</th><th>增强</th><th>复核</th></tr>'+''.join(lines)+'</table>')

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
