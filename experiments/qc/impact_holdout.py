"""Generate an offline Canvas holdout and exercise every page in Chromium.

Run with .venv/bin/python experiments/qc/impact_holdout.py. Only pages.json and
its referenced HTML belong in the judge's input. Labels and proof stay offline.
"""
import hashlib
import json
import math
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright


OUT = Path(__file__).resolve().parents[2] / "evaluation/v2/qc/crossover/impact_holdout"
QUERY = ("请制作一份单文件 HTML，用 72 个连续工作日的模拟数据演示日 K 线与成交量。"
         "日期和价格刻度清晰，鼠标悬停展示日期、开高低收和成交量，并能对照图上走势和量柱。"
         "滚轮缩放后可按住主图左右拖动，能查看完整时间范围的最早和最晚交易日。")


def series():
    data = []
    day = date(2025, 3, 3)
    while len(data) < 72:
        if day.weekday() < 5:
            i = len(data)
            start = 48 + .1*i + 3*math.sin(i/6) + math.sin(i*1.7)
            end = start + 1.7*math.cos(i*1.4)
            data.append([day.isoformat(), round(start, 2), round(max(start, end)+.6, 2),
                         round(min(start, end)-.7, 2), round(end, 2), 45 + (i*37 % 65)])
        day += timedelta(days=1)
    return data


HTML = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>模拟日线 · 行情观察</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#101823;color:#e2edf5;font:15px system-ui}
main{width:min(96%,1180px);margin:4vh auto}
header,footer{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px}
h1{font-size:22px} footer{color:#95a9bc;padding-top:18px}
section{position:relative;background:#162435;border-radius:12px}
canvas{display:block;width:100%;height:clamp(420px,72vh,660px);cursor:crosshair;touch-action:none}
aside{position:absolute;pointer-events:none;background:#213954;color:white;
border:1px solid #7192b3;box-shadow:0 3px 10px #11203166;border-radius:8px;
display:flex;align-items:center;justify-content:space-around;flex-wrap:wrap;@STYLE@}
aside[hidden]{display:none}
</style>
<main><header><h1>行情观察　/　模拟日线</h1><span id="dates"></span></header>
<section><canvas></canvas><aside hidden></aside></section>
<footer><span>模拟数据 · 72 个工作日 · 成交量单位为万股</span>
<span>滚轮缩放　按住拖动平移　悬停查看明细</span></footer></main>
<script>
const rows=@ROWS@;
const plot=document.querySelector('canvas'), g=plot.getContext('2d');
const tip=document.querySelector('aside'), dates=document.querySelector('#dates');
let count=rows.length, first=0, w,h, step, grab=null;
const left=38, clamp=(n,min,max)=>Math.max(min,Math.min(n,max));
function line(x,y,r,b,color='#304558'){
  g.strokeStyle=color;g.beginPath();g.moveTo(x,y);g.lineTo(r,b);g.stroke();
}
function paint(idx=-1){
  w=plot.clientWidth; h=plot.clientHeight;
  let scale=devicePixelRatio;
  if(plot.width!==Math.round(w*scale)||plot.height!==Math.round(h*scale)){
    plot.width=Math.round(w*scale);plot.height=Math.round(h*scale);
  }
  g.setTransform(scale,0,0,scale,0,0);
  g.clearRect(0,0,w,h);
  const right=w-75, upper=70, lower=h*.66, bottom=h-42;
  step=(right-left)/count;
  const x=i=>left+(i+.5)*step, y=v=>upper+(62-v)*(lower-upper)/19;
  const view=rows.slice(first,first+count);
  dates.textContent=view[0][0]+' 至 '+view[count-1][0];
  g.font='13px system-ui';g.fillStyle='#bbcee1';g.textAlign='left';
  for(let v=44;v<=60;v+=4){
    line(left,y(v),right,y(v));g.fillText(v.toFixed(2),right+9,y(v)+4);
  }
  line(left,lower,right,lower);line(left,bottom,right,bottom);
  g.fillText('万股',right+9,lower+18);
  for(let j=0;j<=4;j++){
    const i=Math.round(j*(count-1)/4);
    line(x(i),upper,x(i),bottom);g.textAlign='center';
    g.fillText(view[i][0].slice(5),x(i),bottom+24);
  }
  view.forEach(([date,o,hi,lo,c,vol],i)=>{
    g.fillStyle=c>=o?'#ff776e':'#32d4b4';
    line(x(i),y(hi),x(i),y(lo),g.fillStyle);
    const a=x(i)-step*.34;
    g.fillRect(a,Math.min(y(o),y(c)),step*.68,Math.max(1,Math.abs(y(o)-y(c))));
    g.fillRect(a,bottom,step*.68,-vol*(bottom-lower)/119);
  });
  tip.hidden=idx<0;
  if(idx<0)return;
  line(x(idx),upper,x(idx),bottom,'#d6e1ec');
  const [date,o,hi,lo,c,vol]=view[idx];
  tip.innerHTML=[date,'开 '+o.toFixed(2),'高 '+hi.toFixed(2),'低 '+lo.toFixed(2),
    '收 '+c.toFixed(2),'量 '+vol+' 万股'].map(t=>'<span>'+t+'</span>').join('');
}
plot.onwheel=e=>{
  e.preventDefault();
  const n=clamp(Math.round(count*(e.deltaY<0?.72:1.39)),12,rows.length);
  first=clamp(@ANCHOR@,0,rows.length-n);
  count=n;paint();
};
plot.onpointerdown=e=>{
  plot.setPointerCapture(e.pointerId);
  grab={start:e.clientX,offset:first};paint();
};
plot.onpointermove=e=>{
  if(grab){
    const target=grab.offset+Math.round((grab.start-e.clientX)/step);
    const last=rows.length-count;
    first=@PAN@;
    paint();
  }else paint(clamp(Math.floor((e.offsetX-left)/step),0,count-1));
};
plot.onlostpointercapture=()=>{grab=null;paint()};
plot.onpointerleave=()=>{if(!grab)paint()};
window.onresize=()=>paint();
paint();
</script></html>"""


def cases():
    normal = "clamp(target,0,last)"
    center = "first+Math.round((count-n)/2)"
    strip = "left:4%;top:8px;width:92%;height:44px;font-size:14px"
    yield center, normal, strip, "OK", "居中缩放，双向拖动可达两端，悬浮明细位于图外留白。"
    yield "rows.length-n", normal, strip, "OK", "放大默认已到最晚一天，右拖能到最早一天，反向可返回。"
    yield center, "clamp(target,0,grab.offset)", strip, "S1", "放大后仅能右拖至较早日期，无法左拖返回或抵达末日。"
    yield center, "last>=16?clamp(target,6,last-6):clamp(target,0,last)", strip, "S1", (
        "放大后可双向平移，但首尾各六个工作日拖不到。")
    yield center, normal, "left:13%;bottom:7%;width:74%;height:33%;font-size:21px;display:grid;grid-template-columns:auto auto;padding:16px", "S1", (
        "悬停时不透明浮窗持续遮住大部分量柱，无法同时观察量价。")
    yield center, normal, "left:4%;bottom:calc(100% - 76px);width:92%;height:44px;font-size:14px", "S3", (
        "悬浮条下沿与竖向网格顶端轻微重叠，读数和观察量价不受影响。")


def replay(page, path, data):
    page.goto(path.as_uri())
    chart = page.locator("canvas").bounding_box()
    x, y, w, h = (chart[k] for k in ("x", "y", "width", "height"))
    mouse = page.mouse
    dates = page.locator("#dates")

    def read():
        return dates.inner_text().split(" 至 ")

    evidence = {"original": read()}
    assert read() == [data[0][0], data[-1][0]]
    for pos in (.25, .67):
        mouse.move(x+w*pos, y+h*.48)
        values = page.locator("aside").inner_text()
        row = next(r for r in data if r[0] in values)
        assert all(f"{v:.2f}" in values for v in row[1:5]) and f"量 {row[-1]} 万股" in values
        evidence[str(pos)] = values
    assert evidence["0.25"] != evidence["0.67"]
    page.screenshot(path=str(OUT/"proof"/(path.stem+".png")))
    for _ in range(3):
        before = dates.inner_text()
        mouse.wheel(0, -160)
        page.wait_for_function("s=>document.querySelector('#dates').innerText!==s", arg=before)
    evidence["zoom"] = read()
    for direction, start, end in [("right",.21,.79), ("left",.79,.21), ("return",.21,.79)]:
        moves = []
        for _ in range(5):
            mouse.move(x+w*start, y+h*.43)
            mouse.down()
            mouse.move(x+w*end, y+h*.43, steps=3)
            mouse.up()
            moves.append(read())
            if len(moves)>1 and moves[-1]==moves[-2]:
                break
        evidence[direction] = moves
    return evidence


def main():
    data = series()
    pages, labels, proof = {}, {}, {}
    (OUT/"proof").mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width":1280, "height":810}, offline=True)
        for anchor, pan, style, level, desc in cases():
            html = (HTML.replace("@ROWS@", json.dumps(data)).replace("@STYLE@", style)
                    .replace("@ANCHOR@", anchor).replace("@PAN@", pan))
            key = hashlib.sha256(html.encode()).hexdigest()[:12]
            path = OUT/(key+".html")
            path.write_text(html, encoding="utf-8")
            pages[key] = {"query": QUERY, "path": str(path)}
            labels[key] = {"level":level, "desc":desc}
            rec = proof[key] = replay(page, path, data)
            a, b = rec["right"][-1][0], rec["left"][-1][1]
            assert rec["right"][-1] == rec["return"][-1]
            if "grab.offset" in pan:
                assert a == data[0][0] and rec["left"][-1] == rec["right"][-1]
            elif "last-6" in pan:
                assert (a,b) == (data[6][0], data[-7][0])
            else:
                assert [a,b] == rec["original"]
            assert (rec["zoom"][1] == data[-1][0]) == (anchor=="rows.length-n")
            print(key, level, rec["zoom"], a, b, flush=True)
        browser.close()
    for name, items in [("pages",pages),("labels",labels),("proof/actions",proof)]:
        (OUT/(name+".json")).write_text(json.dumps(items, ensure_ascii=False, indent=2,
                                                 sort_keys=True)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
