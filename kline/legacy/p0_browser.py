"""Offline replay. Persist actual text and downloads independently of the scorer."""
import re, sys, hashlib
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright, Error
from kline.scoring.collect_kline_evidence import CANVAS_AUDIT, hover_samples, frames, drag, probe_brush
from kline.legacy.qc_replay import queries, DATA, ROOT, save

OUT=ROOT/"evaluation/p0/browser"


def capture(page, qid, path):
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)[:150]))
    page.set_default_timeout(2000)
    page.goto(path.as_uri(),timeout=12000)
    page.wait_for_timeout(450)
    states={}
    def snap(name):
        frames(page)
        chart=page.evaluate_handle("""()=>[...document.querySelectorAll('canvas,svg')]
            .filter(el=>el.clientWidth>300).sort((a,b)=>b.clientHeight-a.clientHeight)[0]""").as_element()
        state=states[name]={"text":page.locator("body").inner_text()[:3000]}
        if chart:
            chart.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
            box=chart.bounding_box()
            state["tips"]=hover_samples(page,chart,box)[0]
        state["errors"]=errors.copy()
        errors.clear()
        return chart
    def press(pattern):
        page.get_by_text(re.compile(pattern)).filter(visible=True).first.click()
    chart=snap("initial")
    try:
        if chart and not qid.endswith('K04'):
            box=chart.bounding_box()
            page.mouse.move(box['x']+.5*box['width'],box['y']+.35*box['height'])
            page.mouse.wheel(0,-600)
            snap('zoom')
            drag(page,box,.82,.18)
            snap('pan')
            page.reload(timeout=12000)
            page.wait_for_timeout(410)
        if qid=="kline_08":
            select=page.locator('select').first
            if page.get_by_text('按月查看',exact=True).count():
                press('^按月查看$')
            for m in range(1,12):
                if select.count():
                    label=next(x for x in select.locator('option').all_text_contents() if x.startswith(f'2026-{m:02d}'))
                    select.select_option(label=label)
                    select.evaluate("el=>el.dispatchEvent(new Event('change',{bubbles:true}))")
                else:
                    press(f'^0?{m}月$')
                snap(f'2026-{m:02d}')
        if qid=="kline_09":
            for name in ['周线','日线']:
                press('^'+name+'$')
                snap(name)
        if qid=="kline_04":
            for name in ['原始','前复权']:
                press('^'+name+'报价')
                snap(name)
                with page.expect_download() as event:
                    press(r'(导出|下载).*(明细|CSV|行情|数据)')
                file=event.value.path()
                if file.stat().st_size<2000000:
                    states[name]["csv"]=file.read_text('utf-8-sig')
        if qid=="kline_05":
            plot=snap('reset')
            states['brush']=probe_brush(page,plot)
    except (Error,StopIteration,UnicodeError) as exc:
        states['incomplete']=str(exc)[:220]
    return dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),states=states)


def batch(q):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="msedge")
        for run in q["runs"]:
            tid=run['run_id']
            ws=DATA/'tasks'/tid/'workspace'
            page=browser.new_page(offline=True,viewport={"width":1440,"height":900})
            page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(ws.as_uri()+"/") else r.abort())
            page.add_init_script("("+CANVAS_AUDIT+")()")
            data=capture(page,q['id'],ws/run['pages'][0])
            save(OUT/(tid+'.json'),data)
            print(tid,data['states'].get('incomplete',''),flush=True)
            page.close()
        browser.close()


if __name__=="__main__":
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(batch,[q for q in queries() if len(sys.argv)==1 or q['id'] in sys.argv]))
