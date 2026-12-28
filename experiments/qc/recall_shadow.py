"""Label-free replay. Rank possible occlusions for review, never charge them."""
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from .fresh_run import D
from .merge_run import save
from .general import lost_pixels

def probe(folder):
    scores=[]
    with Image.open(folder/'base.jpg') as f:
        base=f.convert('RGB')
    for i in range(3):
        path=folder/f'hover{i}.jpg'
        if path.exists():
            with Image.open(path) as shot:
                if shot.size==base.size:
                    _,count=lost_pixels(base,shot.convert('RGB'))
                    scores.append(count/base.width)
    return folder.name,sorted(scores,reverse=True)[1] if len(scores)>=2 else None

def replay():
    for name,root in [('old',D.parent/'general_p0/all'),('new',D)]:
        folders=sorted(f.parent for f in (root/'supplemental/B').glob('*/base.jpg'))
        with ThreadPoolExecutor(4) as pool:
            save(D/f'shadow_{name}.json',dict(pool.map(probe,folders)))
if __name__=='__main__':replay()
