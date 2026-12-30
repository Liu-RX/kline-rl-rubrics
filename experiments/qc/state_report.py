"""Replay the independent probe branches from retained decisions. No calls to models."""
from html import escape
from urllib.parse import quote
from pathlib import Path
from collections import Counter
from .probe_replay import D,cohort,load_rows,save,read
from .state_review import validate,apply
from .merge_match import paid,digest
from .merge_report import csvout
from kline.scoring.formal_reward import reprice

ROOT=D/'p0'


def link(path,text):
    relative=Path(path).relative_to(D)
    assert (D/relative).is_file(),path
    return f'<a href="{quote(str(relative))}" target="_blank" rel="noopener">{escape(text)}</a>'


def replay(k):
    p=D/'B/reviewed/results'/(k+'.json')
    d=read(p)
    assert digest(d)==read(D/'B/seal'/p.name)
    reprice(d,policy='B')
    for stage in ['goals','visual']:
        if k not in cohort(stage):continue
        folder=ROOT/('visual-v2' if stage=='visual' else stage)/k
        if stage=='goals' and (ROOT/'paired'/k/'verdict.json').exists():
            folder=ROOT/'paired'/k
        if not (folder/'verdict.json').exists():
            d.setdefault('stateReview',{})[stage]=dict(status='unavailable',folder=str(folder))
            continue
        meta=read(folder/'probe.json')
        if (ROOT/'axes2'/k/'probe.json').exists():
            meta['twoAxisZoom']=read(ROOT/'axes2'/k/'probe.json').get('twoAxisZoom')
        report=read(folder/'verdict.json')
        r=validate(dict(checks=report['checks'],issues=report['accepted']+report['held']),stage,meta,paid(d))
        if meta.get('twoAxisZoom'):r['twoAxisZoom']=True
        d=apply(d,r,stage,folder)
    return d


def main():
    pages=read(D/'pages.json')
    old={r['key']:r for r in load_rows('policies.csv')}
    misses=load_rows('misses.csv')
    counts=Counter()
    attempts=Counter()
    for stage,logs in [('visual',['visual-v2']),('goals',['goals-more','goals-retry','goals-judge','paired'])]:
        for log in logs:
            path=D/(log+'.log')
            if not path.exists():continue
            for line in path.read_text().splitlines():
                tokens=line.split()
                if len(tokens)>2 and tokens[1]=='request':
                    attempts[stage,tokens[0]]+=1
    results=[]
    cards=[]
    for k,r in old.items():
        d=replay(k)
        stage_data=d.get('stateReview',{})
        target=ROOT/'combined'/(k+'.json')
        save(target,d)
        after=round(d['rewardScores']['B']*100)
        before=int(float(r['NeonB']))
        body=''
        for stage,block in stage_data.items():
            name={'goals':'交互','visual':'视觉'}[stage]
            n=attempts[stage,k]
            if n>1:body+=f'<p>{name}共记录 {n} 次请求（含重试或追加取证）</p>'
            if block.get('status')=='unavailable':
                counts[stage+' unavailable']+=1
                body+=f'<p>{name}复核未完成，保留原判</p>'
                continue
            folder=Path(block['folder'])
            counts[stage+' completed']+=1
            body+='<p>'+link(folder/'verdict.json',name+'模型原始提议')+'</p>'
            for label in ['accepted','held']:
                for x in block[label]:
                    status='未采信' if label=='held' else ('并入 '+x['same'] if x['same'] else '新扣分')
                    counts[stage+' '+status.split()[0]]+=1
                    links='　'.join(link(folder/(j+'.jpg'),j) for j in x['frames'])
                    body+=f'<p><b>{name} · {status} · {x["level"]}</b>　{links}</p><p>{escape(x["why"])}</p>'
        roots=read(ROOT/'roots'/k/'result.json')
        restored=[x for x in roots['rows'] if x['after'] and not x['before']]
        for x in restored:
            body+='<p><b>仅恢复描述 · '+escape(x['after'])+'</b>　'+escape(x['issue'])+'</p>'
        if not stage_data and not restored:continue
        results.append(dict(key=k,group=r['group'],before=before,after=after,delta=after-before,
                            goals=stage_data.get('goals',{}).get('status','completed' if 'goals' in stage_data else ''),
                            visual=stage_data.get('visual',{}).get('status','completed' if 'visual' in stage_data else ''),descriptions=len(restored)))
        title=escape(r['title'])
        labels='、'.join(escape(x['issue']) for x in misses if x['key']==k)
        links='　'.join([link(pages[k]['path'],'查看产物'),link(target,'回放账本'),link(D/'repriced/B'/(k+'.json'),'基线账本')])
        cards.append((after-before,not restored,k,f'<details><summary><strong>{before} → {after}</strong>　{k} · {title[:54]}</summary><p>{title}</p>{links}<p>原未命中意见　{labels or "无"}</p>{body}</details>'))
    csvout(D/'p0_changes.csv',results)
    print(counts,Counter((x['group'],x['delta']) for x in results))
    html="""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>专项回放 · Neon High</title><style>body{margin:2em auto;padding:0 4%;max-width:1040px;font:16px/1.7 system-ui;background:#f2f6f8;color:#17324a}details{background:white;padding:14px;margin:10px 0;border-radius:10px}summary{cursor:pointer}a,strong{color:#006660}b{color:#99440e}</style>
<h1>专项回放 · Neon High</h1><p>按 B 方案计算。交互、视觉两轮各自从相同的冻结判决开始，合并回放已取得的证据。仅展示参与专项实验或恢复匹配的页面。箭头为分数变化，补充描述不重复扣分。原未命中意见只用于对照，新扣分不一定与其对应。</p>
<p><a href="rewards.html">原始分数与 65 条漏检</a>　<a href="p0_changes.csv">分数明细</a></p>"""
    for stage,name in [('goals','交互'),('visual','视觉')]:
        n=counts[stage+' completed']
        html+=f'<b>{name}完成 {n}/{n+counts[stage+" unavailable"]}</b>　'
    html+='<p>模型原始提议可能被后续核验排除，最终扣分以回放账本为准。未完成的复核保留原判。</p>'
    (D/'p0.html').write_text(html+''.join(x[-1] for x in sorted(cards)))

if __name__=='__main__':main()
