"""Bounded browser observations for agent follow-up in the finance harness."""
import hashlib
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from kline.scoring.collect_kline_evidence import CANVAS_AUDIT
from kline.scoring.kline_qc_evidence import DOM_TEXT_QUALITY, VISUAL_QC_FINDINGS

WIDTH, HEIGHT = 1440, 900
HOOK = """() => {
  const entries = new Map();
  window.__reviewText = entries;
  const proto = CanvasRenderingContext2D.prototype;
  const draw = proto.fillText;
  proto.fillText = function(text, x, y, ...rest) {
    const pt = this.getTransform().transformPoint(new DOMPoint(x, y));
    const r = this.canvas.getBoundingClientRect();
    const sx = Math.round(r.x + pt.x * r.width / this.canvas.width);
    const sy = Math.round(r.y + pt.y * r.height / this.canvas.height);
    if (r.width && r.height) {
      const key = [this.canvas.id, sx, sy].join(':');
      entries.set(key, [String(text).slice(0,90), sx, sy, performance.now()]);
      if (entries.size > 2500) entries.delete(entries.keys().next().value);
    }
    return draw.call(this, text, x, y, ...rest);
  };
}"""
OBSERVE = """() => {
  const visible = el => {
    const r = el.getBoundingClientRect();
    return r.width && r.height && r.right > 0 && r.bottom > 0 &&
           r.x < innerWidth && r.y < innerHeight &&
           getComputedStyle(el).visibility !== 'hidden' && getComputedStyle(el).display !== 'none';
  };
  const rect = el => {
    const r = el.getBoundingClientRect();
    return [r.x,r.y,r.width,r.height].map(Math.round);
  };
  const elements = selector => Array.from(document.querySelectorAll(selector)).filter(visible);
  const controls = elements('button,input,select,summary,[role=button],[role=slider],canvas,svg')
    .slice(0,38).map(el => ({tag:el.tagName, id:el.id, rect:rect(el),
      text:(el.ariaLabel || el.title || el.innerText || '').trim().slice(0,90),
      value:el.value ?? null, type:el.type ?? null}));
  const canvas = Array.from(window.__reviewText?.values() || []).sort((a,b)=>b[3]-a[3])
    .filter((v,i,a) => v[3] >= a[0][3]-500).slice(0,100).map(v=>v.slice(0,3));
  return {viewport_width: innerWidth, scroll_y: Math.round(scrollY), document_height: document.documentElement.scrollHeight,
    visible_text: document.body.innerText.slice(0,4200), controls, recent_canvas_text: canvas};
}"""


TOOLTIP_MARKERS = r"""() => {
  const tips = Array.from(document.querySelectorAll('[role="tooltip"],[id*="tip" i],[class*="tooltip" i]'))
    .filter(el => {
      const b = el.getBoundingClientRect(), s = getComputedStyle(el), text = el.innerText || '';
      return b.width > 80 && b.height > 30 && b.right > 0 && b.x < innerWidth &&
        b.bottom > 0 && b.y < innerHeight && s.visibility === 'visible' && +s.opacity > 0.65 &&
        /(20\d\d[-/]\d\d[-/]\d\d)/.test(text) && /(开盘|开\s|open)/i.test(text);
    }).map(el => el.getBoundingClientRect());
  const out = [];
  for (const canvas of document.querySelectorAll('canvas')) {
    const b = canvas.getBoundingClientRect();
    if (!b.width || !b.height) continue;
    for (const op of window.__klineQcPaint?.get(canvas) || []) {
      if (op.kind !== 'text' || !/(最高|最低|high|low)\s*\d/i.test(op.caption)) continue;
      const [l,t,r,d] = op.box;
      const [x1,y1,x2,y2] = [b.x+l*b.width/canvas.width,b.y+t*b.height/canvas.height,
                             b.x+r*b.width/canvas.width,b.y+d*b.height/canvas.height];
      for (const tip of tips) {
        const overlap = Math.max(0,Math.min(x2,tip.right)-Math.max(x1,tip.left)) *
                        Math.max(0,Math.min(y2,tip.bottom)-Math.max(y1,tip.top));
        const portion = overlap / Math.max(1,(x2-x1)*(y2-y1));
        if (portion >= 0.35 && overlap >= 14) {
          out.push({kind:'tooltip_marker_overlap',label:op.caption,portion:+portion.toFixed(2)});
        }
      }
    }
  }
  return out.slice(0,8);
}"""

def coordinates(page, args, keys):
    point = [args.get(k) for k in keys]
    if any(type(value) is not int for value in point) or not (0 <= point[0] < page.viewport_size["width"] and 0 <= point[1] < HEIGHT):
        raise ValueError("point outside viewport")
    return point


def act(page, request):
    action = request["action"]
    args = request.get("args", {})
    if action == "observe":
        return
    if action == "reset":
        page.reload(wait_until="load", timeout=10000)
        return
    if action == "resize":
        width = args.get("width")
        if width not in (760, WIDTH):
            raise ValueError("unsupported viewport")
        page.set_viewport_size({"width":width,"height":HEIGHT})
        return
    x, y = coordinates(page, args, ("x", "y"))
    if action == "hover":
        page.mouse.move(x, y, steps=7)
    elif action == "click":
        page.mouse.click(x, y)
    elif action == "drag":
        target_x, target_y = coordinates(page, args, ("to_x", "to_y"))
        page.mouse.move(x, y)
        page.mouse.down()
        try:
            page.mouse.move(target_x, target_y, steps=18)
        finally:
            page.mouse.up()
    elif action == "wheel":
        delta = args.get("delta")
        if type(delta) is not int or not -1000 <= delta <= 1000:
            raise ValueError("wheel delta must be an integer within ±1000")
        page.mouse.move(x, y)
        page.mouse.wheel(0, delta)
    else:
        raise ValueError("unsupported browser action")


def main():
    workspace, declared, output = Path(sys.argv[1]), json.loads(sys.argv[2]), Path(sys.argv[3])
    entries = [(workspace / name).resolve() for name in declared]
    if not entries or any(not p.is_relative_to(workspace.resolve()) or p.suffix.lower() != ".html"
                          for p in entries):
        raise ValueError("invalid local HTML entry")
    entry = entries[0]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path="/deployment/bin/chromium", headless=True)
        context = browser.new_context(offline=True, viewport={"width": WIDTH, "height": HEIGHT},
                                      accept_downloads=False, service_workers="block")
        context.route("**/*", lambda route: route.continue_()
                      if route.request.url.startswith(workspace.resolve().as_uri() + "/") else route.abort())
        context.add_init_script("(" + CANVAS_AUDIT + ")();(" + HOOK + ")()")
        page = context.new_page()
        page.goto(entry.as_uri(), wait_until="load", timeout=10000)
        for line in sys.stdin:
            req = json.loads(line)
            capture_id = req["id"]
            try:
                if not capture_id.startswith("E") or not capture_id[1:].isdigit():
                    raise ValueError("invalid capture id")
                if page.url != entry.as_uri():
                    page.goto(entry.as_uri(), wait_until="load", timeout=10000)
                if req["action"] == "open":
                    choice = req.get("args", {}).get("file_index")
                    if type(choice) is not int or not 0 <= choice < len(entries):
                        raise ValueError("invalid HTML index")
                    entry = entries[choice]
                    page.goto(entry.as_uri(), wait_until="load", timeout=10000)
                else:
                    act(page, req)
                page.wait_for_timeout(350)
                state = page.evaluate(OBSERVE)
                state["geometry_candidates"] = page.evaluate(TOOLTIP_MARKERS) + page.evaluate(DOM_TEXT_QUALITY)[:10]
                for plot in page.locator("canvas:visible, svg:visible").all()[:8]:
                    box = plot.bounding_box(timeout=1200)
                    if box and box["width"] >= 220 and box["height"] >= 88:
                        state["geometry_candidates"].extend(plot.evaluate(VISUAL_QC_FINDINGS, timeout=1200))
                state["geometry_candidates"] = state["geometry_candidates"][:25]
                png = page.screenshot(path=output / (capture_id + ".png"), timeout=8000)
                result = {"id": capture_id, "action": req["action"], "args": req.get("args", {}),
                          "image_sha256": hashlib.sha256(png).hexdigest(),
                          "current_file": declared[entries.index(entry)], **state}
            except Exception as error:
                result = {"id": capture_id, "error": type(error).__name__}
            print(json.dumps(result, ensure_ascii=False), flush=True)
        browser.close()


if __name__ == "__main__":
    main()

