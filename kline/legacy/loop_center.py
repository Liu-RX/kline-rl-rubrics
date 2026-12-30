"""Recapture the chart in view before judging visibility or clipping."""
from kline.legacy.loop_probe import *


def capture(q):
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='msedge')
        for r in q['runs']:
            t=r['run_id']
            ws=DATA/'tasks'/t/'workspace'
            folder=LOOP/'shots'/t
            p=b.new_page(offline=True,viewport=dict(width=1440,height=900))
            p.route('**/*',lambda a:a.continue_() if a.request.url.startswith(ws.as_uri()+'/') else a.abort())
            p.goto((ws/r['pages'][0]).as_uri())
            p.wait_for_timeout(520)
            el=p.evaluate_handle("()=>[...document.querySelectorAll('canvas,svg')].filter(e=>e.clientWidth>260).sort((a,b)=>b.clientHeight-a.clientHeight)[0]").as_element()
            el.evaluate("x=>x.scrollIntoView({block:'center',behavior:'instant'})")
            box=el.bounding_box()
            p.wait_for_timeout(180)
            p.screenshot(path=folder/'center.png')
            p.mouse.move(box['x']+.5*box['width'],box['y']+.3*box['height'])
            p.mouse.wheel(0,-550)
            p.wait_for_timeout(350)
            p.mouse.move(1,1)
            p.wait_for_timeout(350)
            el.evaluate("x=>x.scrollIntoView({block:'center',behavior:'instant'})")
            p.screenshot(path=folder/'centerzoom.png')
            p.close()
        b.close()


if __name__=='__main__':
    with ThreadPoolExecutor(5) as pool:list(pool.map(capture,held()))
