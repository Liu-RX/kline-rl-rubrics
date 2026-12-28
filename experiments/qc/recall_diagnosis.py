"""Offline paired accounting. No imports from this report into judging."""
import csv, json, re
from collections import Counter
from .fresh_report import D,read,save
from .evidence import axis_review

def family(s):
    s=s.split('疑点')[0].replace(' ','')
    for pattern,label in [
        ('日期.*(裁|截|不完整)|日期被裁','日期裁切'),
        ('双日期|日期.*重复|重复.*日期|[两三二]个日期|两处日期','重复日期'),
        ('(无|没有|缺少)(独立)?(悬浮|浮窗)','无浮窗'),
        ('(标签|量峰|标注).*(超出|越界|溢出|裁切)|超出.*边界','标注出界'),
        ('悬浮|浮窗|浮层|浮动|交互时.*日期|鼠标.*远','浮层及联动'),
        ('刻度|坐标轴|纵轴|横轴|轴区|日期.*重叠|读数重叠','轴与刻度'),
        ('重叠|遮挡|压盖|覆盖|遮盖|交叠','图元遮挡'),
        ('平移|放大|缩小|拖|铺满|缩放|滚动|交互|留白','操作与范围')]:
        if re.search(pattern,s):return label
    return '其他'

def tally(xs):
    return [sum(bool(x['hit']) for x in xs),len(xs)]

def compare():
    def rows(d):
        with (d/'issues.csv').open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
    old=[dict(x,hit=x['after'],group=x['scope']) for x in rows(D.parent/'quality') if x['scope'] in ('明确','疑点')]
    new=[x for x in rows(D) if x['group']!='补查']
    for x in old+new:x['family']=family(x['issue'])
    report={}
    for group in ('明确','全部'):
        a,b=[[x for x in xs if group=='全部' or x['group']==group] for xs in (old,new)]
        report[group]={'总计':[tally(a),tally(b)]}
        for label in sorted({x['family'] for x in a+b}):
            report[group][label]=[tally([x for x in xs if x['family']==label]) for xs in (a,b)]
    save(D/'family.json',report)
    rate=sum(a[1]*b[0]/b[1] for k,(a,b) in report['明确'].items() if k!='总计' and b[1])
    print(report,'new weighted as old',rate/report['明确']['总计'][0][1])
    return new

def probes():
    # Match the first axis hint selector of restored.live. Count positions, not issues.
    stats={}
    for k in read(D/'pages.json'):
        src=D/'visual/browser'/k/'geometry'/k
        candidates=list(axis_review(read(src/'frames.json'),True))
        labels={tuple(sorted(t[0] for t in x['evidence']['labels'])) for x in candidates}
        d=read(D/'reviewed/results'/(k+'.json'))
        stats[k]=dict(axisPairs=len(labels),extra=len(d['mandatory']['extra']),shots=len(d['shots']))
    save(D/'probe_counts.json',stats)
    print('axis any/multiple',sum(x['axisPairs']>0 for x in stats.values()),sum(x['axisPairs']>1 for x in stats.values()),'extra',sum(x['extra']>0 for x in stats.values()))

def trace(new):
    from .merge_report import csvout
    human=read(D/'htrace1.json')+read(D/'htrace2.json')
    serious=read(D/'severe_trace.json')
    with (D/'issues.csv').open(encoding='utf-8-sig') as f:refs=list(csv.DictReader(f))
    def uid(x):return x['key'],int(x['num'])
    for name,items,target in [
        ('human',human,[x for x in new if x['group']=='明确' and not x['hit']]),
        ('severe',serious,[x for x in refs if x['confirmed']=='True' and x['grade'] not in ('S0','S1')])]:
        lookup={uid(x):x for x in items}
        assert len(items)==len(lookup) and set(lookup)==set(map(uid,target))
        out=[]
        for x in target:
            t=lookup[uid(x)]
            out.append(dict(key=x['key'],num=x['num'],issue=x['issue'],grade=x['grade'],
                category=x.get('family',x['group']),stage=t['stage'],why=t['why'],path=t['path']))
        print(name,Counter(t['stage'] for t in out))
        if name=='human':
            for g in sorted({r['category'] for r in out}):
                print(g,Counter(r['stage'] for r in out if r['category']==g))
        csvout(D/(name+'_misses.csv'),out)
    overlay=[x for x in refs if x['confirmed']=='True' and re.search('浮窗|提示框',x['issue'])]
    with (D.parent/'quality/issues.csv').open(encoding='utf-8-sig') as f:
        previous=[x for x in csv.DictReader(f) if x['scope']=='补查' and '浮窗' in x['issue']]
    for name,items in [('old',previous),('new',overlay)]:
        v=read(D/f'shadow_{name}.json')
        for frac in [.2,1/3,.5]:
            top=sorted(v,key=lambda k:v[k] if v[k]!=None else -1,reverse=True)[:round(len(v)*frac)]
            print(name,len(top),sum(x['key'] in top for x in items),len(items),
                  sum(x['key'] in top and not x.get('hit',x.get('after')) for x in items))
    past=read(D.parent/'p0_150/report.json')['pages']
    raw=[y for x in past if not x['old'] for y in x['labels']]
    print('prior 100',len(raw),sum(bool(x['h']) for x in raw))
    counts=Counter()
    for k,items in read(D/'geo_candidates.json').items():
        hints={(x['hint']['kind'],x['hint'].get('label')) for x in read(D/'visual/results'/(k+'.json'))['checks']}
        labels={(a,b) for a,b,c in items}
        counts['labels']+=len(labels)
        counts['passed']+=len(labels&hints)
        counts['droppedPages']+=bool(labels-hints)
    print(counts)

if __name__=='__main__':
    trace(compare())
    probes()
