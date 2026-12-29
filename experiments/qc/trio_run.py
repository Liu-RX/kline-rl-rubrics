import sys,os
name,arm,stage=sys.argv[1:]
assert name in ('base','blind')
os.environ['KLINE_ROW_QC']='off' if name=='base' else 'all'
os.environ['QC_BROWSER_SLOTS']={'visual':'3','review':'3','B':'3'}.get(stage,'1')
from . import next100 as run
from .merge_run import HOME
run.D=HOME/'trio200'/name
run.main(arm,stage)
