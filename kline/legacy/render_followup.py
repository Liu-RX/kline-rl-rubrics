"""Separate post-blind diagnostic for line-shaped dojis and navigator duplicates."""
from kline.legacy.render_probe import *
from kline.legacy.render_check import fit,candles
from kline.legacy.p0_market import OUT,load_actor
from collections import Counter


def probe(t,view):
    w=DATA/'tasks'/t/'workspace'
    path=next(w/f for f in read(w/'delivery.json')['files'] if f.endswith('.html'))
    extra=""" if(name==='lineTo'&&this.__point&&this.__point[1]===y&&Math.abs(x-this.__point[0])<40)
    g.boxes.push([(x+this.__point[0])/2,y,y,this.strokeStyle,Math.abs(x-this.__point[0])]);
    """
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='msedge')
        p=b.new_page(offline=True,viewport=dict(width=1440,height=900))
        p.add_init_script('('+TRACE.replace("if(name==='lineTo'&&",extra+"if(name==='lineTo'&&")+')()')
        p.goto(path.as_uri())
        p.wait_for_timeout(500)
        plot=p.evaluate(GET)[0]
        plot['lines']=[r for r in plot['lines'] if r[1]<plot['height']*.85]
        result=fit(candles(plot),view)
        print(t,result['status'],result.get('checked'),result.get('missing'))
        save(BASE/'supplement'/(t+'.json'),result)
        b.close()


if __name__=='__main__':
    t='kline_extra_K08__r02'
    probe(t,read(OUT/'market'/(t+'.json'))['view'])
    t='kline_extra_K07__r02'
    rows=load_actor(DATA/'tasks'/t/'workspace','002044.SZ')['rows']
    probe(t,{d:{k:v*r['f']/rows['2026-10-16']['f'] for k,v in r.items() if k in 'ohlc'}
             for d,r in rows.items() if '2026-08-04'<=d<='2026-09-21'})
