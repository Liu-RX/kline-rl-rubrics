"""Compile offline rule matrix and link each decision to the actual delivered files."""
import json
from pathlib import Path
from urllib.parse import quote
from .hold_metrics import HOME,QS,read_all,load,write
from .challenge import pagefile

def build():
    metrics,refs,stages,base,allruns=read_all()
    write(HOME/'metrics.json',metrics)
    dataset=[]
    def link(p):
        if not p.is_file() or HOME.resolve() not in p.resolve().parents:raise ValueError(str(p))
        return quote(p.relative_to(HOME).as_posix())
    for q in QS:
        group=load(HOME/'B'/(q+'__r01')/'criteria.json')
        group['id']=q
        group['cases']=[]
        for k in sorted(stages['I']):
            if not k.startswith(q+'__'):continue
            folder=HOME/'reviews/B/recovery'/k
            root=HOME/'B'/k/'submission'
            files=load(root/'delivery.json')['files']
            entry=pagefile(root)
            extra=[(n,link(root/n)) for n in files if root/n!=entry and (root/n).is_file() and n!='final_answer.md']
            case=dict(key=k,html=link(entry),answer=link(root/'final_answer.md'),extra=extra,
                first=link(folder/'first.png'),refs=refs.get(k,{}),scores={a:v[k]['score'] for a,v in stages.items()},
                history={a:[r['score'] for r in v[k]['rows']] for a,v in stages.items()},
                old=stages['A'][k]['rows'],rounds=[],actions=[],proof=[])
            for a,d in allruns.items():
                if k not in d:continue
                raw=base[a][k]
                arm=HOME/'reviews'/a/'recovery'/k
                rows=[]
                for t,r,b in zip(group['items'],d[k]['rows'],raw['rows']):
                    item=dict(score=r['score'],why=r['why'],stage=r.get('stage','B'),base=b['score'],reason=b['why'])
                    if t['visual']:
                        item['image']=link(HOME/'verified'/a/k/raw['audit']['run']/f"{t['id']}.png")
                        item['unread']=t['id'] in raw['audit']['unread']
                    elif r.get('source') and (arm/r['source']).is_file():item['source']=link(arm/r['source'])
                    rows.append(item)
                case['rounds'].append(dict(score=d[k]['score'],rows=rows))
            for item in load(folder/'actions.json'):
                case['actions'].append([item['name'],link(folder/item['shot']) if 'shot' in item else ''])
            for name,label in [('before.png','缩放前'),('panned.png','平移后'),('beyond.png','缩放边界'),('again.png','再放大'),
                               ('ledger.json','金融核验'),('limits.json','浮窗读数'),('I.json','全部判分')]:
                if (folder/name).exists():case['proof'].append([label,link(folder/name)])
            for name,label in [('desktop','独立桌面'),('narrow','独立窄屏'),('hover','独立悬停')]:
                p=HOME/'visual'/f'{k}__{name}.png'
                if p.exists():case['proof'].append([label,link(p)])
            group['cases'].append(case)
        dataset.append(group)
    payload=json.dumps(dict(data=dataset,m=metrics),ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    template=Path(__file__).with_name('hold_dashboard.html').read_text()
    (HOME/'index.html').write_text(template.replace('/*DATA*/',payload))

if __name__=='__main__':build()
