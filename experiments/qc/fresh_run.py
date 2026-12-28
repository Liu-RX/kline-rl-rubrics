from . import merge_run as batch
from .merge_run import HOME,read,run,ThreadPoolExecutor
import sys
D=HOME/'quality100'
batch.OUT=run.OUT=D
def main(stage):
 import os
 os.environ.update(QC_AGENT_WORKERS="12",QC_BROWSER_SLOTS="2",QC_EXTRA_WORKERS="7")
 if stage=='generate':
  with ThreadPoolExecutor(42) as pool:list(pool.map(run.generate,[(k,p['query']) for k,p in read(D/'pages.json').items()]))
 else:batch.main(stage)
if __name__=='__main__':main(sys.argv[1])
