"""Fresh official runs on a fixed panel, with no access to audit labels."""
from . import eight_run as run
from .blind50 import OUT,HOME,save,read,ThreadPoolExecutor,sys
from concurrent.futures import as_completed
DEST=HOME/'formal_batch'
def main(stage):
    run.OUT=DEST
    if stage=='start':
        old=read(HOME/'real50/pages.json')
        pages={k:old[k] for k in '10856212a4 62f2647ea0 2b415f29f8 1cda3b4af1 f610fe7586 fa6776becd'.split()}
        new=read(OUT/'pages.json')
        for k in '8954617002 1dc2f78cde ea4c5176af 36001be7e3 5dbb62a562'.split():
            pages[k]=new[k]
            save(DEST/'rules'/(k+'.json'),read(OUT/'rules'/(k+'.json')))
        save(DEST/'pages.json',pages)
        save(DEST/'inputs.json',{k:v['path'] for k,v in pages.items()})
        with ThreadPoolExecutor(8) as ex:list(ex.map(run.generate,[(k,p['query']) for k,p in pages.items()]))
    elif stage=='agent':run.agents()
    else:run.stage(stage)
if __name__=='__main__':main(sys.argv[1])
