"""Capture actual label strings, including clipped prefixes invisible in the screenshot."""
from kline.legacy.loop_probe import *


def batch_edges(q):
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='msedge')
        for r in q['runs']:
            w=DATA/'tasks'/r['run_id']/'workspace'
            p=b.new_page(offline=True,viewport=dict(width=1440,height=900))
            p.route('**/*',lambda a:a.continue_() if a.request.url.startswith(w.as_uri()+'/') else a.abort())
            p.add_init_script('('+INSTRUMENT+')()')
            p.goto((w/r['pages'][0]).as_uri())
            p.wait_for_timeout(500)
            edges=p.evaluate("""()=>Array.from(document.querySelectorAll('canvas')).filter(c=>c.clientWidth>260)
            .flatMap(c=>(c.labels||[]).filter(([t,l,u,r,d])=>l<-1||u<-1||r>c.width+1||d>c.height+1)
            .map(([t,l,u,r,d])=>({text:t,box:[l,u,r,d],size:[c.width,c.height]})))""")
            save(LOOP/'edges'/(r['run_id']+'.json'),edges)
            p.close()
        b.close()


if __name__=='__main__':
    with ThreadPoolExecutor(5) as pool:list(pool.map(batch_edges,held()))
