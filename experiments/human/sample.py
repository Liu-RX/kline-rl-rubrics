import csv,json,random,hashlib,subprocess,collections,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
D=ROOT/'evaluation/v2/knowledge'
dims='candle_text_overlap axis_text_overlap element_overlay edge_clipping interaction candle_render content_axis usability'.split()
def select():
    rows=[r for r in csv.DictReader((ROOT.parent/'inventory.csv').open()) if r['query_K']==r['label_K']==r['html_count']=='1' and r['result'] in ('fail','pass') and re.search('K线|日K|蜡烛',r['preview'],re.I)]
    random.Random(20261225).shuffle(rows)
    sources=collections.Counter()
    seen=set()
    out=[]
    for d in dims*2+['pass']*8:
        pool=[r for r in rows if r['query_hash'] not in seen and (r['result']=='pass' if d=='pass' else 'fail' in r[d] and r['notes']=='1')]
        r=min(pool,key=lambda r:sources[r['source']])
        seen.add(r['query_hash'])
        sources[r['source']]+=1
        out.append(r)
    return out
if __name__=='__main__':
    rows=select()
    (D/'labels.json').write_text(json.dumps(rows,ensure_ascii=False))
    remote='/data/users/renxi/28182-history-11274-20261221/'
    paths=[f"samples/{r['id']}/{name}" for r in rows for name in ['query.txt','artifacts/']]
    subprocess.run(['rsync','-az','--files-from=-','-r','jinrong:'+remote,str(D)],input='\n'.join(paths)+'\n',text=True,check=True)
    for n,r in enumerate(rows):
        key=f'h{n:02}'
        query=(D/'samples'/r['id']/'query.txt').read_text().strip()
        assert hashlib.sha256(query.encode()).hexdigest()==r['query_hash']
        page=D/json.loads(r['html_paths'])[0]
        assert page.is_file()
        (D/'queries').mkdir(exist_ok=True)
        (D/'queries'/f'{key}.txt').write_text(query)
        print(key,r['source'],page.stat().st_size,query[:22])
    (D/'inputs.json').write_text(json.dumps({f'h{n:02}':json.loads(r['html_paths'])[0] for n,r in enumerate(rows)}))
