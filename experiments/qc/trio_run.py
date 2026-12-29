import sys,os
name,arm,stage=sys.argv[1:]
assert name in ('base','blind')
os.environ['KLINE_ROW_QC']='off' if name=='base' else 'all'
if stage in ('visual','review','B','final'):
    os.environ['QC_BROWSER_SLOTS']=os.getenv('QC_'+stage.upper()+'_BROWSER_SLOTS',os.getenv('QC_BROWSER_SLOTS','3'))
else:
    os.environ.setdefault('QC_BROWSER_SLOTS','1')
os.environ.setdefault('QC_REVIEW_WORKERS','40')
from . import next100 as run
from .merge_run import HOME
run.D=HOME/'trio200'/name
from .trio_lock import exclusive
# Resume under the lock so two launchers cannot both claim the same files.
with exclusive(run.D/arm,stage):
    if stage=='impact':
        from .trio_prefetch import batch
        run.configure(arm)
        batch(run.D/arm)
    else:
        run.main(arm,stage)
