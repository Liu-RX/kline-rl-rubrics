"""Probe zoom followed by an extreme pan, recording evidence without scoring."""
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright
from kline.scoring.collect_kline_evidence import drag, CANVAS_AUDIT, PLOT_STATE
from kline.legacy.qc_replay import DATA, AUDIT, queries, save


def probe(q):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="msedge")
        for run in q["runs"]:
            tid=run["run_id"]
            folder=AUDIT/"navigation"/tid
            folder.mkdir(parents=True,exist_ok=True)
            ws=DATA/"tasks"/tid/"workspace"
            page=browser.new_page(offline=True,viewport={"width":1440,"height":900})
            page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(ws.as_uri()+"/") else r.abort())
            page.add_init_script("("+CANVAS_AUDIT+")()")
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)[:160]))
            page.goto((ws/run["pages"][0]).as_uri(),timeout=12000)
            page.wait_for_timeout(450)
            plot=page.evaluate_handle("""()=>[...document.querySelectorAll('canvas,svg')]
                .filter(el=>el.clientWidth>300).sort((a,b)=>b.clientHeight-a.clientHeight)[0]""").as_element()
            record={}
            if plot:
                plot.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
                box=plot.bounding_box()
                canvas=plot.evaluate("el=>el.tagName==='CANVAS'")
                for state in ("initial","zoom","pan"):
                    errors.clear()
                    if state=="zoom":
                        page.mouse.move(box["x"]+box["width"]*.5,box["y"]+box["height"]*.35)
                        page.mouse.wheel(0,-600)
                    if state=="pan":
                        drag(page,box,.82,.18)
                    page.wait_for_timeout(380)
                    record[state]=plot.evaluate(PLOT_STATE) if canvas else {"svg":True}
                    record[state]["errors"]=list(dict.fromkeys(errors))
                    page.screenshot(path=folder/(state+".png"))
            save(folder/"probe.json",record)
            page.close()
        browser.close()


if __name__=="__main__":
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(probe,queries()))
