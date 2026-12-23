"""Reproducible browser diagnostics. A probe alone never assigns a score."""
import json
from concurrent.futures import ThreadPoolExecutor
from .pangu import DATA,OUT,save
from .tools import Tools


def probe(t):
    def call(tool,**args):
        t.call(dict(tool=tool,**args))
        return t.log[-1].get('result',{})
    call('view')
    def chart():
        boxes=call('center_chart').get('charts',[])
        return max(boxes,key=lambda b:b['width']*b['height'],default=None)
    def point(b,u):
        return dict(x=round(b['x']+u*b['width']),y=round(b['y']+.45*b['height']))
    b=chart()
    if b:
        for u in (.28,.85):
            call('hover',**point(b,u))
        # Sample distinct visible panels, ignoring stacked canvases at the same position.
        tested=[point(b,.5)]
        for other in t.log[1]['result']['charts']:
            xy=point(other,.5)
            if (len(tested)<4 and other['width']>300 and 0<=xy['y']<900 and
                    all(abs(xy['y']-v['y'])>65 or abs(xy['x']-v['x'])>150 for v in tested)):
                tested.append(xy)
                call('hover',**xy)
        call('zoom',dy=-240,**point(b,.55))
        dst=point(b,.62)
        call('drag',**point(b,.38),x2=dst['x'],y2=dst['y'])
    call('reset',width=480)
    chart()


def run(r):
    home=DATA/'tasks'/r['id']/'workspace'
    for j,page in enumerate(r['pages']):
        folder=OUT/'panels'/r['id']/str(j)
        folder.mkdir(parents=True,exist_ok=True)
        if (folder/'log.json').exists():
            continue
        t=Tools(home/page,None,folder,home)
        try:
            probe(t)
            save(folder/'log.json',t.log)
        finally:
            t.close()


if __name__=='__main__':
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(run,json.loads((OUT/'cases.json').read_text())))
