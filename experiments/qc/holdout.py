from .sample import *
if __name__=='__main__':
    seen={r['query_hash'] for folder in [D/'audit.json',D/'labels.json',PREV/'labels.json'] for r in read(folder)}
    rows=[r for r in csv.DictReader((ROOT.parent/'inventory.csv').open()) if r['query_K']=='1' and r['result']=='fail' and r['notes']=='1']
    random.Random(39802).shuffle(rows)
    valid=[]
    for r in rows:
        if r['query_hash'] not in seen:
            seen.add(r['query_hash']);valid.append(r)
        if len(valid)==150:break
    save(D/'held.json',valid)
