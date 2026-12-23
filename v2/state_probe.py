"""Optional targeted UI observations driven by requested interactions."""
import re
from concurrent.futures import ThreadPoolExecutor
from .trial import BASE,DATA,OUT,load,save
from .tools import Tools


def states(c):
    query=load(OUT/'rules'/(c['query_id']+'.json'))['query']
    home=DATA/'tasks'/c['id']/'workspace'
    folder=BASE/'states'/c['id']
    folder.mkdir(parents=True,exist_ok=True)
    t=Tools(home/c['pages'][0],None,folder,home)
    def call(tool,**kw):
        t.call(dict(tool=tool,**kw))
        return t.log[-1].get('result',{})
    def main():
        b=call('center_chart')['charts']
        return max(b,key=lambda a:a['width']*a['height'])
    try:
        result=call('view')
        save(folder/'body.json',dict(body=t.p.locator('body').inner_text()[:6000]))
        labels=t.p.locator('button,[role=button],label,.btn').all_inner_texts()
        for pattern,action in [('周线|周K','week'),('框选|区间选择','select'),('滑块|缩略条','slider')]:
            if not re.search(pattern,query):continue
            candidates=[s.strip() for s in labels+result['after'].splitlines() if re.search(pattern,s) and len(s.strip())<14]
            candidates=[x for x in candidates if not re.search('清除|取消|重置',x)]
            if action=='select' and not candidates:
                candidates=[x for x in labels if re.search('模式.*平移',x)]
            if candidates and action!='slider':
                call('click',text=min(candidates,key=len))
            b=main()
            x,y=int(b['x']+b['width']*.32),int(b['y']+b['height']*.43)
            if action=='week':
                call('hover',x=x,y=y)
                call('table')
            if action=='select':
                call('drag',x=x,y=y,x2=x+int(b['width']*.31),y2=y+12)
            if action=='slider':
                call('zoom',x=x,y=y,dy=-360)
                box=t.p.evaluate("""()=>Array.from(document.querySelectorAll('canvas,svg,[class*=slider],[class*=brush],[class*=navigator]'))
                .map(x=>x.getBoundingClientRect()).filter(b=>b.width>300&&b.height>=10&&b.height<110).sort((a,b)=>b.y-a.y)[0]""")
                native=t.p.locator('input[type=range]:visible')
                if native.count():
                    element=native.first
                    element.scroll_into_view_if_needed()
                    box=element.bounding_box()
                    ratio=element.evaluate('e=>(+e.value-Number(e.min))/(Number(e.max||100)-Number(e.min)||1)')
                    x=int(box['x']+8+(box['width']-16)*ratio)
                    y=int(box['y']+box['height']/2)
                    call('drag',x=x,y=y,x2=x+int(box['width']*(.2 if ratio<.5 else -.2)),y2=y)
                elif box:
                    x,y=int(box['x']+.5*box['width']),int(box['y']+.5*box['height'])
                    call('drag',x=x,y=y,x2=x+115,y2=y)
        save(folder/'log.json',t.log)
        print(c['id'],[(e['call']['tool'],e.get('error','')[:18]) for e in t.log],flush=True)
    finally:
        t.close()


if __name__=='__main__':
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(states,load(BASE/'cases.json')))
