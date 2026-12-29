from . import next100 as run
from .merge_run import HOME
import sys
name,arm,stage=sys.argv[1:]
assert name in ('base','blind')
run.D=HOME/'trio200'/name
run.main(arm,stage)
