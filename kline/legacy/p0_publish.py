"""Publish local workspace evidence without uploading actor data."""
import json
from collections import Counter
from statistics import mean
from itertools import combinations
from urllib.parse import unquote
from kline.agent.p0_agent import OUT,AUDIT,read,save,Workspace,DATA,spec
from kline.legacy.p0_check import htmlrows

HERE=OUT/'dashboard'


def measures(qs,key):
    groups=[[r[key] for r in q['runs']] for q in qs]
    values=sum(groups,[])
    gaps=[abs(a-b) for group in groups for a,b in combinations(group,2)]
    return dict(mean=mean(values),perfect=values.count(1),ties=gaps.count(0),gap=mean(gaps))


def publish():
    source=(AUDIT/'dashboard/data.js').read_text('utf8')
    qs=json.JSONDecoder().raw_decode(source.split(' = ',1)[1])[0]
    library=source.split('window.SCREENING = ',1)[1].split('window.QC =',1)[0]
    totals=Counter()
    for q in qs:
        rules=read(OUT/'spec'/(q['id']+'.json'))
        assert rules==spec(q)
        n=len(rules['objective'])
        q['changes']={str(i):'复核' for i,t in enumerate(rules['objective'],1)
                      if i==n or t!=q['rules']['objective'][i-1]}
        q['rules']=rules
        for r in q['runs']:
            tid=r['run_id']
            name=tid+'.json'
            c=read(OUT/'checks'/name)
            m=read(OUT/'market'/name)
            d=read(OUT/'decisions'/name)
            assert d['workspace']==Workspace(DATA/'tasks'/tid/'workspace').digest
            source_html=DATA/'tasks'/tid/'workspace'/r['pages'][0]
            outside=[day for day,_ in htmlrows(source_html.read_text('utf-8-sig')) if day not in m['view']]
            if outside:
                save(OUT/'outside'/name,dict(window=m['window'],outside=outside,
                    hover=[x for state in c['actions'].values() for x in state['hover'] if x.get('outside')]))
            feedback=OUT/'feedback'/name
            rows=d['rows'].copy()
            if q['id'] in ('kline_04','kline_05','kline_08','kline_09'):
                rows.update(read(feedback)['rows'])
            html=next(iter(c['files'].values()))
            indicators=OUT/'indicators'/name
            readings=read(indicators) if indicators.exists() else []
            revisit=html['mismatches']>0 or any(x['exceeds'] for x in readings)
            if revisit:rows.update(read(OUT/'review'/name)['rows'])
            visual=r['rows'][n-1:]
            old=r['rows'][:n-1]
            new=old+[None]
            updates=[]
            for key,row in rows.items():
                i=int(key)-1
                prev=new[i]
                if not row[0] and (not prev or prev[0]):
                    updates.append(dict(index=i,category='新规则' if not prev else '操作复核',previous=prev,reason=row[1]))
                if prev and not prev[0] and row[0]:raise ValueError((tid,key,'lost prior finding'))
                new[i]=row
            assert all(v and v[0] in (0,1) for v in new)
            assert len(visual)==len(rules['subjective'])
            r.update(before=r['score'],rows=new+visual,receipt='../published/'+name)
            r['score']=mean(x[0] for x in r['rows'])
            selected=[a for x in d['tools'] for a in x['results'] if a.get('text')]
            assert selected
            actions=c['actions']
            tips=[x for a in actions.values() for x in a['hover'] if len(x.get('checked',{}))==5]
            assert all(html['fields'].get(k)==c['n'] for k in 'ohlcv')
            info=dict(days=c['n'],outside=len(outside),diff=html['mismatches'],symbol=c['symbol'],files=len(m['files']),
                      vendor='腾讯行情' if m['dividends'] else 'iFind',borrowed=len(m['borrowed']),
                      reads=[x['path'] for x in selected],tips=len(tips),states=list(actions),
                      brush=len(c.get('brush',[])),feedback=feedback.exists(),indicators=len(readings),review=revisit)
            r['audit']=dict(updates=updates,reviewed=list(rows),reference=True,proof='../checks/'+name,
                            flags=r['audit']['flags'],workspace=info)
            save(OUT/'published'/name,dict(rules=rules,rows=r['rows'],score=r['score'],before=r['before'],audit=r['audit']))
            totals.update(products=1,before=sum(not v[0] for v in old),after=sum(not v[0] for v in new),
                          affected=int(bool(updates)),reviewed=len(rows),objective=n,days=c['n'],tips=len(tips),
                          reads=len(selected),brush=info['brush'],states=len(actions))
            for link in [*r['shots'].values(),*r['links'],r['receipt'],r['audit']['proof']]:
                assert (HERE/unquote(link)).is_file(),link
    report=dict(totals,baseline=measures(qs,'before'),current=measures(qs,'score'))
    save(OUT/'summary.json',report)
    print(report)
    template=(AUDIT/'dashboard/index.html').read_text('utf8').replace('客观质检','Workspace 行情')
    (HERE/'index.html').write_text(template,'utf8')
    (HERE/'data.js').write_text('window.ATOMIC = '+json.dumps(qs,ensure_ascii=False)+';\nwindow.SCREENING = '+library+
                                '\nwindow.QC = '+json.dumps(report)+';','utf8')


if __name__=='__main__':
    HERE.mkdir(parents=True,exist_ok=True)
    publish()
