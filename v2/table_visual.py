"""Only check explicitly requested table styling. Capture first and last rendered record."""
from concurrent.futures import ThreadPoolExecutor
from .trial import BASE,DATA,load,save
from .tools import Tools
from .gateway import ask

def run(c):
    k=c['id']
    spec=load(BASE/'release'/(c['query_id']+'.json'))
    items=[i for i in spec['items'] if i['ref']=='V11' and i['kind']=='visual']
    if not items:return
    folder=BASE/'style'/k
    folder.mkdir(exist_ok=True,parents=True)
    home=DATA/'tasks'/k/'workspace'
    t=Tools(home/c['pages'][0],None,folder,home)
    try:
        t.launch()
        table=t.p.locator('table:visible').first
        for n,loc in enumerate([table.locator('tr').first,table.locator('tr').last],1):
            loc.evaluate('el=>el.scrollIntoView({block:"center",behavior:"instant"})')
            t.call(dict(tool='view'))
    finally:
        t.close()
    result,meta=ask('qwen4-max','按题面仅检查明细表视觉要求。仅凭首末截图。未要求吸顶不可扣分。给0/0.5/1，未看到则null。只返回 {"score":分数,"why":"视觉证据"}',dict(query=spec['query']),[(folder/f'{j}.png').read_bytes() for j in [1,2]])
    save(folder/'result.json',dict(result=result,**meta))

if __name__=='__main__':
    with ThreadPoolExecutor(3) as p:list(p.map(run,load(BASE/'cases.json')))
