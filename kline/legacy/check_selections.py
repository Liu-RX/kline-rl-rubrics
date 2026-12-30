"""Replay distinct selections when the task requires range statistics."""
import re
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright
import kline.scoring.atomic as atomic
from kline.scoring.atomic import ROOT, ask, queries, read, save, Services
from kline.legacy.screen_local import BASE, DATA
from kline.legacy.judge_atomic import act, validate


def review(run):
    key = run["run_id"]
    path = BASE/"results"/(key+".json")
    result = read(path)
    directory = DATA/"tasks"/key/"workspace"
    folder = BASE/"selection"/key
    folder.mkdir(parents=True,exist_ok=True)
    images = []
    evidence = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        for label,left,right in [("S1",.15,.39),("S2",.55,.78)]:
            page = browser.new_page(offline=True,viewport={"width":1440,"height":900})
            page.goto((directory/run["pages"][0]).as_uri())
            page.get_by_role("button",name=re.compile("^框选|^模式：平移")).first.click(timeout=3000)
            chart = page.locator("canvas,svg").first
            chart.evaluate("el=>el.scrollIntoView({block:'center'})")
            page.wait_for_timeout(500)
            box = chart.bounding_box()
            action = dict(action="drag",args=dict(x=round(box["x"]+left*box["width"]),
                y=round(box["y"]+.4*box["height"]),to_x=round(box["x"]+right*box["width"]),
                to_y=round(box["y"]+.4*box["height"])))
            act(page,action)
            page.wait_for_timeout(400)
            evidence[label]=[action,page.locator("body").inner_text()[:3000]]
            images.append((label,page.screenshot()))
            page.close()
        browser.close()
    save(folder/"actions.json",evidence)
    for name,png in images:
        (folder/(name+".png")).write_bytes(png)
    objective = result["rules"]["objective"]
    indices = [i for i,text in enumerate(objective) if "框选" in text]
    payload = dict(rules=[objective[i] for i in indices],actions=evidence)
    verdict = ask("""你是浏览器评判agent。核对S1和S2两次框选的真实页面状态。区分选区统计与始终不变的全区间卡片。
逐条给0/1及证据，列举两个不同的日期或数值。输出JSON {"rows":[[1,"证据"],...]}。""",payload,images)
    validate(verdict["rows"],dict(objective=payload["rules"],subjective=[]))
    for i,row in zip(indices,verdict["rows"]):
        result["rows"][i]=row
    result["selection"]=evidence
    result["score"]=validate(result["rows"],result["rules"])
    save(path,result)
    print(key,verdict["rows"][-1],flush=True)


if __name__=="__main__":
    atomic.client=Services.load(ROOT.parent/"1214_model_api_config")
    with ThreadPoolExecutor(4) as pool:
        for q in queries():
            if "框选" in q["query"]:
                list(pool.map(review,q["runs"]))
