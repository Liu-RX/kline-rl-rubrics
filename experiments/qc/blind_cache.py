"""Reclaim only regenerable per-case geometry after visual evidence is copied out."""
from .blind50 import OUT,time
import shutil
def cleanup():
    root=OUT/'visual'
    for _ in range(1800):
        done=list((root/'results').glob('*.json'))
        for p in done:
            k=p.stem
            folder=root/'browser'/k/'geometry'/k
            if (folder/'capture.json').is_file() and (root/'supplement'/k/'expanded.json').exists():
                shutil.rmtree(folder)
        if len(done)==50:return
        time.sleep(3)
if __name__=='__main__':cleanup()
