"""Fresh tool discovery against archived inputs. No verdicts or reference data."""
from .formal_batch import DEST,read,save,run
import sys
def smoke(keys):
    run.OUT=DEST/'tools'
    pages=read(DEST/'pages.json')
    for k in keys:save(run.OUT/'rules'/(k+'.json'),read(DEST/'rules'/(k+'.json')))
    save(run.OUT/'pages.json',{k:pages[k] for k in keys})
    save(run.OUT/'inputs.json',{k:pages[k]['path'] for k in keys})
    run.agents()
if __name__=='__main__':smoke(sys.argv[1:])
