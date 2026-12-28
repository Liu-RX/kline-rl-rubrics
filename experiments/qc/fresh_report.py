"""Join references and independent audits only after each page is sealed."""
from .fresh_audit import PAGES,refs,D,read,save,digest
from .quality_scores import causes,scores
from .quality_report import metrics,csvout
from pathlib import Path
from urllib.parse import quote
import json
from collections import Counter
def comparison(rows,negative):
    """Bootstrap deliveries within strata, keeping all four rewards paired."""
    import random
    from statistics import mean
    rng=random.Random(20261228)
    a=[p for p in rows if p['key'] not in negative]
    b=[p for p in rows if p['key'] in negative]
    if not a or not b:return {}
    samples=[(rng.choices(range(len(a)),k=len(a)),rng.choices(range(len(b)),k=len(b))) for _ in range(2000)]
    result={}
    for col in ('cap','raw','fixed','hybrid'):
        def win(x,y,k):
            return (x[k]>y[k])+.5*(x[k]==y[k])
        delta=[[win(x,y,col)-win(x,y,'cap') for y in b] for x in a]
        size=len(a)*len(b)
        diffs=sorted(sum(delta[i][j] for i in aa for j in bb)/size for aa,bb in samples)
        result[col]=dict(pairs=size,rank=sum(win(x,y,col) for x in a for y in b)/size,
                         delta95=[diffs[50],diffs[1949]],meanOther=mean(x[col] for x in a),
                         meanNegative=mean(x[col] for x in b))
    return result

def report():
    gold=read(D/'gold.json')
    confirm={k:v for i in [1,2] for k,v in read(D/f'confirm{i}.json').items()}
    extra={k:v for i in [1,2] for k,v in read(D/f"extra{i}.json").items()}
    severe={k:v for i in [1,2] if (D/f'severe{i}.json').exists() for k,v in read(D/f'severe{i}.json').items()}
    corrections={(x['key'],x['num']):x for x in read(D/'corrections.json')} if (D/'corrections.json').exists() else {}
    cards=[];rows=[];checks=[];issues=[]
    for k,p in PAGES.items():
        name=k+'.json'
        if not all((D/x/name).exists() for x in ['matches','audit','seal']):continue
        d=read(D/'reviewed/results'/name)
        assert read(D/'seal'/name)==digest(d)
        claims=causes(d)
        levels={i:l for i,l,w in claims}
        preds={a[0]:a[1:] for a in read(D/'audit'/name)}
        assert set(preds)==set(levels)
        human=refs(k)
        allrefs=human+read(D/'blind'/name)['issues']
        hits=read(D/'matches'/name)
        verified={int(a['num']):a for a in confirm.get(k,[])}
        assert len(hits)==len(allrefs)
        notes=[]
        severeMiss=humanMiss=over=False
        for n,(x,m) in enumerate(zip(allrefs,hits),1):
            group='补查' if n>len(human) else '明确' if x['clear'] else '疑点'
            v=verified.get(n,{}) if n<=len(human) else next(t for t in extra[k] if t['num']==n-len(human))
            c=corrections.get((k,n),{})
            orig=m
            m=hits[n-1]=c.get('after',m)
            assert not m or m in levels
            severeMiss|=bool(v.get('confirmed') and levels.get(m) not in ('S0','S1'))
            humanMiss|=group=='明确' and not m
            issues.append(dict(key=k,group=group,num=n,auto=orig,correction=c.get('why',''),level=x['level'],issue=x['issue'],hit=m,grade=levels.get(m,''),confirmed=v.get('confirmed',''),why=v.get('why','')))
            tag='已确认为严重' if v.get('confirmed') else '未确认为严重' if v else ''
            notes.append(f"{tag} {group} {x['level']} · {x['issue']} → {m or '未命中'} "+v.get('why',''))
        for i,l,w in claims:
            independent=severe.get(k,{}).get(i)
            status,grade,why=independent or preds[i]
            over|=l in ('S0','S1') and (status=='no' or grade=='S2')
            checks.append(dict(key=k,id=i,level=l,reviewer='independent' if independent else 'flash',claim=w,status=status,grade=grade,why=why,human=i in hits[:len(human)]))
            notes.append(f"实扣复核 {i} · {status} · {grade}　{why}")
        r=dict(key=k,group=gold[k]['kind'],title=p['query'],**scores(d))
        rows.append(r)
        cards.append(dict(**r,severeMiss=severeMiss,humanMiss=humanMiss,over=over,product=quote(str(Path(p['path']).relative_to(D))),notes=notes,causes=claims,gate=any(a.get('gate') and a.get('actual') in ('S0','S1','S2') for a in d['ledger'])))
    if not rows:return
    stats={'n':len(rows)}
    for g,items in [('clear',[x for x in issues if x['group']=='明确']),('human',[x for x in issues if x['group']!='补查']),('serious',[x for x in issues if x['group']=='明确' and x['level'] in ('S0','S1')]),('verified',[x for x in issues if x['confirmed']==True and x['group']=='明确']),('verifiedExtra',[x for x in issues if x['confirmed']==True and x['group']=='补查']),('combined',[x for x in issues if x['confirmed']==True]),('extra',[x for x in issues if x['group']=='补查'])]:
        stats[g]=dict(n=len(items),hit=sum(bool(x['hit']) for x in items),serious=sum(x['grade'] in ('S0','S1') for x in items))
    for g,items in [('paid',checks),('major',[x for x in checks if x['level'] in ('S0','S1')])]:
        stats[g]=dict(n=len(items),status=Counter(x['status'] for x in items),major=sum(x['status']=='yes' and x['grade'] in ('S0','S1') for x in items),human=sum(x['human'] for x in items))
    for col in ['cap','raw','fixed','hybrid']:
        a=[p[col] for p in rows if p['group']=='pass']
        b=[p[col] for p in rows if p['group']=='fail']
        stats[col]=dict(**metrics(rows,col),wins=sum((x>y)+.5*(x==y) for x in a for y in b),pairsCompared=len(a)*len(b))
    stats['byHuman']=comparison(rows,{x['key'] for x in rows if x['group']=='fail'})
    stats['byVerified']=comparison(rows,{x['key'] for x in issues if x['confirmed']==True})
    stats['explicitPaid']=len({(x['key'],x['hit']) for x in issues if x['group']=='明确' and x['hit']})
    stats['independent']=sum(x['reviewer']=='independent' for x in checks)
    print(stats)
    save(D/'stats.json',stats)
    for f,ls in [('scores',rows),('issues',issues),('checks',checks)]:
        if ls:csvout(D/(f+'.csv'),ls)
    template=Path(__file__).with_name('quality_board.html').read_text()
    template=template.replace('62 份交付',str(len(rows))+' 份新交付').replace('上轮','人工').replace('f(p.previous)',"(p.group==='pass'?'通过':'未通过')").replace('留出','新样本').replace('p.fixed=Math.max','p.fixed=p.gate?0:Math.max').replace('　−','　固定扣 −').replace('popup/','reviewed/results/').replace('../general_p0/index.html','checks.csv').replace('前版证据','实扣复核').replace("+'/36'","+'/'+(data.filter(p=>p.group==='pass').length*data.filter(p=>p.group==='fail').length)").replace('<option value="sealed50">调试集</option>','').replace('<option value=sealed50>调试集</option>','').replace('<option value=changed>本轮变动</option>','').replace('复核变动','核对').replace("p.notes.length?'◆ ':''","''")
    summary='　'.join(f"{label} {stats[key]['hit']}/{stats[key]['n']}" for key,label in [('clear','明确问题命中'),('verified','人工严重命中'),('verifiedExtra','补查严重命中')])
    summary+=f"　严重且判重 {stats['combined']['serious']}/{stats['combined']['n']}　严重判罚核实为严重 {stats['major']['major']}/{stats['major']['n']}"
    template=template.replace('</header>',f'<p>{summary}</p></header>').replace('</select>','<option value=humanMiss>明确漏检</option><option value=severeMiss>严重漏检或降级</option><option value=over>严重误扣或高估</option></select>').replace("g===p.group","g===p.group||p[g]===true").replace('原始账本</a>','''原始账本</a>　<a href="rules/'+p.key+'.json">Rubric</a>　<a href="supplemental/B/'+p.key+'/base-full.jpg">初始截图</a>''')
    template=template.replace('全部新样本样本','全部新样本').replace('原始分为','触发归零条件时各方案均为 0。原始分为').replace('同一份缺陷，四套评分','K 线质检 · 四套评分对照').replace('参数仅调整固定扣分。','参数仅调整固定扣分。复核中 yes 表示缺陷成立，no 表示不成立或重复，unknown 表示证据不足。复核等级可能与正式判罚不同。')
    (D/'index.html').write_text(template.replace('__DATA__',json.dumps(cards,ensure_ascii=False).replace('<',r'\u003c')))
if __name__=='__main__':report()
