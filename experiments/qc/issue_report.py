"""Read offline manual issue matches only AFTER inference and show supporting frames."""
from html import escape
from .sample import D, PREV, dims, read
import json
from collections import Counter

stages=['rest','sweep','hover','clip','slider']
labels=['Flash 原图','静态轴框','连续缩放','悬停核验','日期裁切','滑块两端']
rows={}
for line in (D/'issues.txt').read_text().splitlines():
    key,*items=line.split()
    rows[key]=[(v.partition(':')[0],v.partition(':')[2].split(',')) for v in items]

def render(base,start,ref,prefix):
    totals=Counter()
    alerts=Counter()
    page=''
    for i,label in enumerate(read(ref/'labels.json')):
        if i<start:continue
        key=f'{prefix}{i:02}'
        issues=rows.get(key,[])
        assert {d for d in dims if 'fail' in label[d]}=={d for a,d in zip('CAOEIRDU',dims)
                                                        if any(t[0]==a for t,_ in issues)},key
        stages_out={s:read(base/'review'/s/(key+'.json')) for s in stages}
        result=stages_out['slider']
        neon=D/'high/gemini-4-neon'/(key+'.json')
        comparison=read(neon)['findings'] if neon.exists() else []
        path=(base/read(base/'inputs.json')[key]).relative_to(D)
        details=f'<a href="{escape(str(path),quote=True)}">打开原始交付</a>'
        details+='<p>'+escape(str(json.loads(label['artifact'])))+'</p>'
        n=0
        for title,tags in issues:
            totals['issues']+=1
            matched=[]
            for tag in tags:
                if not tag:continue
                if tag[:1] in ['F','N']:
                    item=(result['visual'] if tag[0]=='F' else comparison)[int(tag[1:])-1]
                    matched.append(tag+(' 偏好' if item['risk'] else ''))
                    if tag[0]=='F':
                        totals['base']+=1
                        totals['baseRisk']+=int(item['risk'])
                else:
                    assert any(t['id']==('I' if tag=='hover' else title[0]) for t in stages_out[tag]['browser']), (key,title,tag)
                    matched.append(labels[stages.index(tag)+1])
            hit=any(t.startswith('F') for t in tags)
            for s in stages:
                hit=hit or s in tags
                totals[s]+=int(hit)
            n+=int(hit)
            details+=f'<p class="{"hit" if hit else "miss"}">{escape(title[1:])}　{escape(" · ".join(matched) or "未命中")}</p>'
        for s in stages:
            alerts[s]+=int(not issues and bool(stages_out[s]['browser']))
        for title,items,folder in [('取证',result['browser'],'instrumented'),('F',result['visual'],'shots'),('N',comparison,'shots')]:
            for j,t in enumerate(items,1):
                detail=escape(t['why'])
                for shot in [t['shot'],t.get('compare')]:
                    if not shot or not shot.isidentifier():continue
                    f=base/folder/key/(shot+'.jpg')
                    if f.exists():detail+=f' <a href="{f.relative_to(D)}">{shot}</a>'
                if t.get('evidence'):detail+='<br>'+escape(json.dumps(t['evidence'],ensure_ascii=False))
                details+=f'<p>{title}{j}　{detail}</p>'
        page+=f'<details><summary>{key}　{str(n)+"/"+str(len(issues)) if issues else "通过对照"}　浏览器线索 {len(result["browser"])}</summary>{details}</details>'
    print(prefix,totals,alerts)
    summary='　'.join(f'{name} {totals[s]}/{totals["issues"]}' for name,s in zip(labels,['base']+stages))
    return f'<h2>{prefix.upper()} 组</h2><p>{summary}</p>'+page

if __name__=='__main__':
    doc="""<!doctype html><meta charset=utf-8><title>具体问题复核</title>
    <style>body{margin:4% auto;width:90%;max-width:1150px;font:16px/1.6 system-ui;color:#183048}
    details{border-top:1px solid #ddd;padding:12px} summary{cursor:pointer;font-weight:600}
    a,.hit{color:#007963}.miss{color:#a94428}p{overflow-wrap:anywhere}</style>
    <h1>具体问题复核 · 56 份交付</h1>
    <p>累计候选召回，含偏好。F 为 Flash，N 为 Neon 子集，编号对应下方证据。绿色表示 Flash 或浏览器证据命中，Neon 单列。只认同一具体缺陷。原始交付请在隔离环境打开。</p>"""
    (D/'issues.html').write_text(doc+render(D,2,D,'n')+render(D/'replay',0,PREV,'h'))
