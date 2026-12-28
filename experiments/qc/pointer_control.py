"""Repeat ambiguous gestures with realistic sampling and full-frame evidence."""
from .rescue import setup,chart,sync_playwright,read,save
from .browser_budget import limited
from pathlib import Path
import re

@limited
def control(p,folder,obs,rows):
    path=folder/'control.json'
    if path.exists():return read(path)
    text=' '.join(str(r['why']) for r in rows.values())
    drag=obs['dragDifference']['change']>.03 or re.search('拖|框选|平移',text)
    pan=re.search('消失|空白|清空|消图|越界|平移|pan[01]',text)
    if not drag and not pan:return {}
    folder.mkdir(parents=True,exist_ok=True)
    output={}
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        page=setup(b,Path(p['path']))
        m=page.mouse
        def shot(name):
            m.move(1,1)
            page.wait_for_timeout(620)
            output[name]=page.locator('body').inner_text()[:1000]
            page.screenshot(path=str(folder/(name+'.jpg')),quality=86)
        def move(start,stop,steps,y=.4):
            x,t,w,h=chart(page)
            m.move(x+w*start,t+h*y)
            m.down()
            m.move(x+w*stop,t+h*y,steps=steps)
            m.up()
        if drag:
            for count in (8,28):
                page.reload()
                page.wait_for_timeout(600)
                move(.23,.72,count)
                shot('repeat'+str(count))
        if pan:
            page.reload()
            page.wait_for_timeout(600)
            chart(page)
            if obs.get('range') and obs['range']!='not switched':
                page.get_by_role('button',name=obs['range'],exact=True).first.click(timeout=1500)
                page.wait_for_timeout(360)
            x,t,w,h=chart(page)
            m.move(x+w*.48,t+h*.45)
            for _ in range(5):
                m.wheel(0,-320)
                page.wait_for_timeout(130)
            shot('beforePan')
            from .rescue import repeated_handlers
            if repeated_handlers(page)<16:
                for _ in range(3):move(.16,.90,12,.44)
                shot('afterPan')
        b.close()
    save(path,output)
    return output
