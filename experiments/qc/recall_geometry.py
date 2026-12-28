"""Replay archived drawing operations before selecting one hint per kind."""
from .fresh_run import D,read
from .merge_run import save
import json
from .geometry import detect
from .extended import overlaps,intersect
import re,gzip,concurrent.futures
def replay(k):
    root=D/'visual/browser'/k/'geometry'/k
    found=set()
    states={**read(root/'frames.json'),**read(root/'sweep.json')}
    for f in root.glob('*.json*'):
        shot=f.name.split('.')[0]
        if not re.fullmatch(r'rest|wheel\d+|zoom(?:_\d+_\d+)?|panRest|drag',shot):continue
        layers=json.loads(gzip.decompress(f.read_bytes())) if f.suffix=='.gz' else read(f)
        for idx,ops in enumerate(layers):
            for h in detect(ops):
                if h['kind'] not in ('candle_text','volume_text'):continue
                a,b,c,d=h['region']
                if c-a>=2 and d-b>=2:found.add((h['kind'],h['label'],shot))
            if shot=='drag' or len(layers)!=len(states.get(shot,[])):continue
            for h in overlaps(ops,states[shot][idx]['box']):
                if h['kind'] in ('wick_text','label_background') and intersect(h['region'],(0,0,1440,900)):found.add((h['kind'],h['label'],shot))
    return k,sorted(found)
if __name__=='__main__':
    with concurrent.futures.ProcessPoolExecutor(5) as pool: save(D/'geo_candidates.json',dict(pool.map(replay,read(D/'pages.json'))))
