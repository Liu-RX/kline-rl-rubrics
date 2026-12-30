"""Disjoint offline audit, two pilots and source-stratified controls."""
from experiments.human.sample import ROOT,D as PREV,dims
from kline.scoring.atomic import read,save
import csv,random,collections,json,hashlib,subprocess
D=PREV.parent/'qc'
if __name__=='__main__':
    rng=random.Random(251226)
    rows=[r for r in csv.DictReader((ROOT.parent/'inventory.csv').open()) if r['result']=='fail']
    rng.shuffle(rows)
    seen={r['query_hash'] for r in read(PREV/'labels.json')}
    audit=[]
    for r in rows:
        if r['query_hash'] not in seen and r['query_K']=='1' and r['notes']=='1':
            audit.append(r);seen.add(r['query_hash'])
        if len(audit)==120:break
    save(D/'audit.json',audit)
    pool=[r for r in csv.DictReader((ROOT.parent/'inventory.csv').open()) if r['query_K']==r['label_K']==r['html_count']=='1' and r['result'] in ('pass','fail')]
    rng.shuffle(pool)
    chosen=[]
    cnt=collections.Counter()
    for d in ['interaction','edge_clipping']+dims*3+['pass']*8:
        valid=[r for r in pool if r['query_hash'] not in seen and (r['result']=='pass' if d=='pass' else 'fail' in r[d] and r['notes']=='1') and (len(chosen)>=2 or sum('fail' in r[t] for t in dims)>=3)]
        r=min(valid,key=lambda x:cnt[x['source']])
        cnt[r['source']]+=1
        seen.add(r['query_hash']);chosen.append(r)
    save(D/'labels.json',chosen)
    paths=[f"samples/{r['id']}/{n}" for r in chosen for n in ['query.txt','artifacts/']]
    subprocess.run(['rsync','-azr','--files-from=-','jinrong:/data/users/renxi/28182-history-11274-20261221/',str(D)],input='\n'.join(paths)+'\n',text=True,check=True)
    for r in chosen:
        base=D/'samples'/r['id']
        assert hashlib.sha256((base/'query.txt').read_text().strip().encode()).hexdigest()==r['query_hash']
        for f in read(base/'artifacts/manifest.json'):
            assert hashlib.sha256((D/f['exported_path']).read_bytes()).hexdigest()==f['sha256']
    save(D/'inputs.json',{f'n{i:02}':json.loads(r['html_paths'])[0] for i,r in enumerate(chosen)})
