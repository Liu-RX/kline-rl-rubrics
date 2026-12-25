"""Replay the same 24 HTML deliveries used by the previous evaluation."""
from .sample import D,PREV,read,save
from . import capture,judge
from concurrent.futures import ThreadPoolExecutor

if __name__=='__main__':
    base=D/'replay'
    base.mkdir(exist_ok=True)
    for name in ('samples','inputs.json'):
        if not (base/name).exists():(base/name).symlink_to((PREV/name).resolve())
    (base/'echarts.min.js').symlink_to((D/'echarts.min.js').resolve()) if not (base/'echarts.min.js').exists() else None
    capture.D=judge.D=base
    def assess(key):
        if not (base/'shots'/key/'log.json').exists():capture.capture(key)
        judge.run((key,judge.MODELS[-1]))
    with ThreadPoolExecutor(6) as pool:list(pool.map(assess,read(base/'inputs.json')))
