"""Capture CSS-pixel geometry and screenshots for the same offline delivery."""
from .full_agent import jobs
from .capture import capture
from concurrent.futures import ThreadPoolExecutor
import sys

def run(key):
    base=jobs[key][0]
    if not (base/'geometry'/key/'frames.json').exists():
        capture(key,geometry=True,base=base)
    capture(key,geometry=True,base=base,sweep=True)

if __name__=='__main__':
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(run,sys.argv[1:]))
