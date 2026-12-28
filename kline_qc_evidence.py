"""Focused evidence for QC checks whose result can be reproduced without a model."""
from collections import defaultdict
import csv
from datetime import datetime, timezone
from decimal import Decimal
import json
import math
from pathlib import Path
import re


CANVAS_QUALITY_HOOK = r"""
  const qcPaint=new WeakMap();
  window.__klineQcPaint=qcPaint;
  function recordQuality(ctx,kind,shape,caption="") {
    if (!shape || !shape.every(Number.isFinite)) return;
    const [x,y,w,h]=shape, transform=ctx.getTransform();
    if (Math.abs(transform.b)>1e-6 || Math.abs(transform.c)>1e-6) return;
    const a=transform.transformPoint({x,y}), b=transform.transformPoint({x:x+w,y:y+h});
    if(!qcPaint.has(ctx.canvas)) qcPaint.set(ctx.canvas,[]);
    const entries=qcPaint.get(ctx.canvas);
    if(entries.length<2400) entries.push({kind,caption,box:[Math.min(a.x,b.x),Math.min(a.y,b.y),
      Math.max(a.x,b.x),Math.max(a.y,b.y)],alpha:ctx.globalAlpha,fill:ctx.fillStyle});
  }
"""


VISUAL_QC_FINDINGS = r"""node => {
  const findings=[], textDefects=[];
  const leakedMarkup=/<\/?(?:b|span|em|strong|div)(?:\s+[^<>]*)?>/i;
  const placeholder=/^(?:(?:null|undefined)\s*(?:月内|区间|[|｜·:：])|(?:[^:：]{1,14}[:：]\s*)?(?:NaN|undefined|null)\s*(?:[%万亿股手]|$))/i;
  const date=/^(?:(?:20)?\d{2}[-/])?\d{1,2}[-/]\d{1,2}$/;
  const month=/^20\d{2}[-/](?:0?[1-9]|1[0-2])$/;
  const extreme=/(?:最高|最低|高点|低点|High|Low)\s*[:：]?\s*\d/i;
  const numeric=/^(?:[$¥]|\s)?[+−-]?\d+(?:\.\d+)?(?:万|亿|[MK%])?$/i;
  const bounds=node.getBoundingClientRect();
  if(!bounds.width||!bounds.height)return findings;
  const isOnScreen=(l,t,r,b)=>r>0&&b>0&&l<innerWidth&&t<innerHeight;
  function inspectText(caption){
    if(textDefects.length<4&&(leakedMarkup.test(caption)||placeholder.test(caption))){
      textDefects.push({kind:'rendered_text_defect',label:caption});
    }
  }
  if(node.tagName.toLowerCase()==='canvas'){
    const ops=window.__klineQcPaint?.get(node)||[], sx=node.width/bounds.width, sy=node.height/bounds.height;
    if(!sx||!sy)return findings;
    const rightTicks=ops.filter(x=>x.kind==='text'&&numeric.test(x.caption)&&x.box[0]>node.width*.80);
    const leftTicks=ops.filter(x=>x.kind==='text'&&numeric.test(x.caption)&&x.box[0]<node.width*.14);
    const axisTicks=[...(rightTicks.length>=3?rightTicks:[]),...(leftTicks.length>=3?leftTicks:[])];
    for(let i=0;i<ops.length;i++){
      const label=ops[i];
      if(label.kind!=='text')continue;
      const [l,t,r,b]=label.box;
      if(!isOnScreen(bounds.left+l/sx,bounds.top+t/sy,bounds.left+r/sx,bounds.top+b/sy))continue;
      inspectText(label.caption);
      const isDate=date.test(label.caption)||(month.test(label.caption)&&t>node.height*.70), isExtreme=extreme.test(label.caption);
      const boundaryNumeric=numeric.test(label.caption)&&((l<0&&r>0)||(r>node.width&&l<node.width));
      const axis=isDate||boundaryNumeric||axisTicks.includes(label);
      if(!axis&&!isExtreme)continue;
      if((axis||isExtreme)&&b>0&&t<node.height&&r>0&&l<node.width){
        const cutoff=Math.max(-l/sx,-t/sy,(r-node.width)/sx,(b-node.height)/sy);
        if(cutoff>=1.5) findings.push({kind:'canvas_text_clipped',label:label.caption,pixels:+cutoff.toFixed(1)});
      }
      for(const occluder of ops.slice(i+1)){
        if(occluder.kind==='text'&&occluder.alpha>=.7&&occluder.caption!==label.caption){
          const [a,c,d,e]=occluder.box;
          const otherAxis=date.test(occluder.caption)||(month.test(occluder.caption)&&c>node.height*.70)
            ||axisTicks.includes(occluder);
          if((axis&&otherAxis)||(isExtreme&&(otherAxis||extreme.test(occluder.caption)))||(axis&&extreme.test(occluder.caption))){
            const overlap=Math.max(0,Math.min(r,d)-Math.max(l,a))*Math.max(0,Math.min(b,e)-Math.max(t,c));
            const share=overlap/Math.max(1,Math.min((r-l)*(b-t),(d-a)*(e-c)));
            if(share>=.25&&overlap/(sx*sy)>=12){
              findings.push({kind:"text_overlap",label:label.caption,other:occluder.caption,portion:+share.toFixed(2)});
            }
          }
        }
        if(occluder.kind!=='fill'||occluder.alpha<.65||typeof occluder.fill!=='string')continue;
        const rgba=occluder.fill.match(/^rgba\(.+, *([\d.]+)\)$/);
        if(rgba&&Number(rgba[1])*occluder.alpha<.65)continue;
        const [a,c,d,e]=occluder.box;
        if(axis&&!isExtreme&&(d-a)>node.width*.25)continue;
        const overlap=Math.max(0,Math.min(r,d)-Math.max(l,a))*Math.max(0,Math.min(b,e)-Math.max(t,c));
        const share=overlap/Math.max(1,(r-l)*(b-t));
        if(share>=(isExtreme ? .10 : .25) && overlap/(sx*sy)>=12){
          findings.push({kind:'canvas_text_covered',label:label.caption,portion:+share.toFixed(2),
                         label_role:isExtreme?'extreme':isDate?'date':'axis_value'});
          break;
        }
      }
      if(findings.length>=8&&textDefects.length>=4)break;
    }
  }else{
    for(const label of node.querySelectorAll('text')){
      const caption=label.textContent.trim(), box=label.getBoundingClientRect();
      if(!box.width||!box.height||!isOnScreen(box.left,box.top,box.right,box.bottom))continue;
      inspectText(caption);
      const sideNumeric=numeric.test(caption)&&(box.left<bounds.left+bounds.width*.12||box.right>bounds.right-bounds.width*.12);
      if(!(date.test(caption)||extreme.test(caption)||sideNumeric))continue;
      if(box.right<=bounds.left||box.left>=bounds.right||box.bottom<=bounds.top||box.top>=bounds.bottom)continue;
      const cutoff=Math.max(bounds.left-box.left,box.right-bounds.right,bounds.top-box.top,box.bottom-bounds.bottom);
      if(cutoff>=1.5&&getComputedStyle(node).overflow==='hidden'){
        findings.push({kind:'svg_text_clipped',label:caption,pixels:+cutoff.toFixed(1)});
      }
    }
  }
  return [...textDefects,...findings.slice(0,8)];
}"""


DOM_TEXT_QUALITY = r"""() => {
  const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT), labels=[];
  let text;
  while((text=walker.nextNode())&&labels.length<220){
    const label=text.nodeValue.trim(), el=text.parentElement;
    if(!el || label.length<2 || label.length>80 || !/[^.，。—,\s]/.test(label)
       || el.closest('svg, table, [role="tooltip"],[id*="tip" i],[class*="tooltip" i],button,select,script,style'))continue;
    const style=getComputedStyle(el);
    if(style.display==="none"||style.visibility!=="visible"||+style.opacity<.85)continue;
    const range=document.createRange();
    range.selectNodeContents(text);
    const rects=range.getClientRects();
    if(rects.length!==1)continue;
    const b=rects[0];
    if(b.width<4||b.height<8||b.left<0||b.top<0||b.right>innerWidth||b.bottom>innerHeight)continue;
    labels.push({label,el,b});
  }
  const findings=[];
  for(let i=0;i<labels.length&&findings.length<5;i++){
    const a=labels[i];
    for(const c of labels.slice(i+1)){
      if(a.label===c.label||a.el.contains(c.el)||c.el.contains(a.el))continue;
      const left=Math.max(a.b.left,c.b.left), top=Math.max(a.b.top,c.b.top);
      const w=Math.min(a.b.right,c.b.right)-left, h=Math.min(a.b.bottom,c.b.bottom)-top;
      if(w*h<15||w<3||h<3)continue;
      const share=w*h/Math.min(a.b.width*a.b.height,c.b.width*c.b.height);
      const stack=document.elementsFromPoint(left+w/2,top+h/2);
      if(share>=.35&&stack.some(el=>a.el.contains(el))&&stack.some(el=>c.el.contains(el))){
        findings.push({kind:"text_overlap",label:a.label,other:c.label,portion:+share.toFixed(2)});
        break;
      }
    }
  }
  return findings;
}"""


SVG_DAILY_LABELS = r"""node => {
  if(node.tagName.toLowerCase()!=='svg')return [];
  const labels=[...node.querySelectorAll('text')];
  const candles=[...node.querySelectorAll('rect')].map(r=>{
    const x=Number(r.getAttribute('x')), w=Number(r.getAttribute('width'));
    return {x:x+w/2,y:Number(r.getAttribute('y')),w};
  });
  const dates=labels.filter(t=>/^\d{2}-\d{2}$/.test(t.textContent.trim()));
  return labels.flatMap(t=>{
    const label=t.textContent.trim(), x=Number(t.getAttribute('x')), y=Number(t.getAttribute('y'));
    if(!/^[+\-−]\d+(?:\.\d+)?%$/.test(label)||Number(label.replace('%','').replace('−','-'))===0)return [];
    if(t.getAttribute('text-anchor')!=='middle'||!candles.some(r=>Math.abs(r.x-x)<1 && y<r.y && r.w>=2))return [];
    const colors=getComputedStyle(t).fill.match(/[\d.]+/g);
    if(!colors||colors.length<3)return [];
    const [r,g,b]=colors.map(Number);
    const color=r-g>35&&r-b>25?'red':g-r>35&&g-b>25?'green':null;
    if(!color)return [];
    const tick=dates.find(z=>Math.abs(Number(z.getAttribute('x'))-x)<.75);
    return [{label,color,x,tick:tick?.textContent.trim()||null}];
  }).slice(0,400);
}"""


SVG_TICK_CANDLES = r"""node => {
  if(node.tagName.toLowerCase()!=='svg')return [];
  const ticks=[...node.querySelectorAll('text')].filter(el=>/^\d{2}-\d{2}$/.test(el.textContent.trim()));
  const wicks=[...node.querySelectorAll('line')].filter(el=>{
    return el.hasAttribute('x1')&&el.getAttribute('x1')===el.getAttribute('x2')
      && !el.hasAttribute('stroke-dasharray') && Number(el.getAttribute('y1'))<Number(el.getAttribute('y2'));
  });
  const bodies=[...node.querySelectorAll('rect')];
  return ticks.flatMap(tick=>{
    const x=Number(tick.getAttribute('x'));
    const wick=wicks.filter(el=>Math.abs(Number(el.getAttribute('x1'))-x)<1);
    if(wick.length!==1)return [];
    const [lo,hi]=['y1','y2'].map(key=>Number(wick[0].getAttribute(key)));
    const ink=getComputedStyle(wick[0]).stroke;
    const body=bodies.find(el=>{
      const [left,top,width,height]=['x','y','width','height'].map(key=>Number(el.getAttribute(key)));
      return width>1 && height>0 && Math.abs(left+width/2-x)<1 && top>=lo-1.5 && top+height<=hi+1.5
        && getComputedStyle(el).fill===ink;
    });
    if(!body)return [];
    const [r,g,b]=ink.match(/[\d.]+/g)?.map(Number)||[];
    const color=r-g>35&&r-b>25?'red':g-r>35&&g-b>25?'green':null;
    return color?[{tick:tick.textContent.trim(),color}]:[];
  });
}"""


def verified_svg_candle_palette(screens, references, query):
    up = "green" if "绿涨红跌" in query else "red" if re.search(r"红涨绿跌|红阳绿阴", query) else None
    if not up or len(references) != 1:
        return None
    expected = defaultdict(list)
    for date, direction in next(iter(references.values())).get("candle_directions", []):
        expected[date[5:]].append(direction)
    for shot in screens:
        actual = {r["tick"]:r["color"] for r in shot.get("qc_tick_candles", []) if len(expected[r["tick"]]) == 1
                  and expected[r["tick"]][0] in {"up", "down"}}
        if len(actual) < 3:
            continue
        mismatched = [day for day, color in actual.items() if (color == up) != (expected[day][0] == "up")]
        return {"compared":list(actual), "mismatched":mismatched,
                "evidence":f"B/{shot['id']}/M: {len(actual)} 个带精确日期刻度的 SVG 蜡烛已按实体及影线颜色逐日匹配冻结开收盘，"
                           + ("有配色不符："+ "、".join(mismatched)+"。" if mismatched else "所测日期全部一致。")}
    return None


def market_factor_transitions(rows, days):
    transitions = []
    for prior, current in zip(days, days[1:]):
        old, new = rows[prior].get("f"), rows[current].get("f")
        if old and new and old != new:
            transitions.append({"date": current, "old": old, "new": new})
    return transitions


def document_adjustment_mismatches(workspace, declared, references):
    # Exact matched factor pair avoids guessing which event a multi-symbol note describes.
    events = [(symbol, event) for symbol, ref in references.items() for event in ref.get("factor_transitions", [])]
    if not events:
        return []
    day = r"(20\d{2}-\d{2}-\d{2})"
    number = r"(\d+(?:\.\d+)?)"
    transition = r"\s*(?:变为|变成|调整为|上调至|下调至|跳变至|跳升至|→|->)\s*"
    patterns = (
        re.compile(r"复权因子.{0,14}?" + day + r"\s*由\s*" + number + transition + number),
        re.compile(r"除权除息日[*\s：:]*" + day + r"\s*[（(]复权因子\s*(?:由\s*)?" + number + transition + number),
    )
    results = []
    for name in declared:
        path = (workspace / name).resolve()
        if not path.is_relative_to(workspace) or path.suffix.lower() not in {".md", ".txt"} or not path.is_file():
            continue
        if path.stat().st_size > 500_000:
            continue
        for line_number, line in enumerate(path.read_text("utf-8-sig", errors="replace").splitlines(), 1):
            line = line.replace("**", "").replace("`", "")
            pair = re.search(r"区间内复权因子在\s*" + day + r"\s*[与和、]\s*" + day + r"\s*两次(?:除息日)?跳变", line)
            if pair and len(references)==1 and len(events)==2:
                actual = sorted(ev["date"] for _,ev in events)
                claimed = sorted(pair.groups())
                if claimed != actual:
                    results.append({"symbol":events[0][0], "claimed_date":claimed, "reference_date":actual,
                                    "evidence":f"{name} 第 {line_number} 行标注因子跳变日 {claimed}，冻结序列为 {actual}"})
            for date, old, new in (match for pattern in patterns for match in pattern.findall(line)):
                matches = [(symbol, ev) for symbol, ev in events
                           if math.isclose(float(old), ev["old"], rel_tol=1e-6)
                           and math.isclose(float(new), ev["new"], rel_tol=1e-6)]
                if len(matches) == 1 and matches[0][1]["date"] != date:
                    symbol, ev = matches[0]
                    results.append({"symbol": symbol, "claimed_date": date, "reference_date": ev["date"],
                                    "evidence": f"D/M: {name} 第 {line_number} 行称 {symbol} 因子于 {date} 变更，"
                                                f"同一因子对的冻结序列实际在 {ev['date']} 变更。"})
    return results


def verified_drawdown_policy(workspace,market,symbol,reference,narrative):
    dates=reference.get("actual",[])
    if len(dates)!=2 or not re.search(r"最早谷底.{0,24}前.{0,8}最早.{0,8}峰值",narrative) or not re.search(
            r"无回撤.{0,60}(?:记|为|置)\s*\*{0,2}\s*0",narrative):
        return None
    start,end=dates
    for source in market.get("source_files",[]):
        if source.get("symbol")!=symbol or "ths_close_price_stock" not in source.get("fields",[]):
            continue
        path=(workspace/"tool_evidence"/source["file"]).resolve()
        if not path.is_relative_to(workspace/"tool_evidence") or not path.is_file():
            continue
        response=json.loads(path.read_text(encoding="utf-8-sig"))
        for table in response.get("tables",[]):
            if table.get("thscode")!=symbol:
                continue
            fields=table.get("table",{})
            close=fields.get("ths_close_price_stock",[])
            factors=fields.get("ths_af_stock")
            if reference.get("basis")=="anchor_adjusted" and not isinstance(factors,list):
                continue
            actual=[(day,Decimal(str(c))*Decimal(str(f))) for day,c,f in zip(
                table.get("time",[]),close,factors if reference.get("basis")=="anchor_adjusted" else [1]*len(close)
            ) if isinstance(day,str) and start<=day<=end and type(c) in (float,int) and type(f) in (float,int)
                and c>0 and f>0]
            if len(actual)!=reference.get("n") or len({day for day,_ in actual})!=len(actual):
                continue
            actual.sort()
            best=Decimal(0)
            maximum_days=0
            peak=actual[0][1]
            peaks=0
            for _,price in actual:
                if price>peak:
                    peak,peaks=price,1
                elif price==peak:
                    peaks+=1
                loss=(peak-price)/peak
                if loss>best:
                    best,maximum_days=loss,peaks
                elif loss and abs(loss-best)<Decimal("1e-18"):
                    maximum_days+=peaks
            if best>0 and maximum_days==1 and abs(float(best)*100-reference["chosen_stats_pct"][1])<1e-6:
                return (f"D/M: 冻结源 {len(actual)} 个交易日按初始口径复算，最大回撤 {float(best):.2%}，峰谷组合唯一。"
                        "正式说明已写明并列时的先谷后峰取舍及无回撤时为 0 的处理。")
    return None


def historical_quote_evidence(market, references, provenance):
    claims = set(re.findall(r"(?:取数时间|取数时点|获取时间)[*\s：:]{0,12}(20\d{2}-\d{2}-\d{2})", provenance))
    if not claims or not references:
        return None
    qualified = {}
    for response in market.get("source_files", []):
        symbol = response.get("symbol")
        reference = references.get(symbol, {})
        dates = reference.get("actual", [])
        bounds = response.get("range", [])
        if len(dates) != 2 or len(bounds) != 2 or bounds[0] > dates[0] or bounds[1] < dates[-1]:
            continue
        fields = response.get("fields", [])
        if not {"ths_open_price_stock", "ths_high_price_stock", "ths_low_stock", "ths_close_price_stock"} <= set(fields):
            continue
        try:
            fetched = datetime.fromtimestamp(float(response["cache_time"]), timezone.utc).date().isoformat()
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            continue
        if fetched in claims and dates[-1] < fetched:
            qualified[symbol] = (dates[0], dates[-1], fetched)
    if qualified.keys() != references.keys():
        return None
    return "M: " + "；".join(f"{symbol} 的冻结供应商响应取于 {fetched}，实际行情窗为 {start} 至 {end}，"
                           "观察窗结束早于取数日" for symbol,(start,end,fetched) in qualified.items()) + "。"


def clean_row_count_evidence(workspace, declared, provider, narrative):
    """Reconcile provider window records, preheat rows and the provided counts."""
    if not provider or any(provider.get(field) != 0 for field in (
        "non_numeric", "ohlc_violations", "negative_volume", "zero_volume", "identical_duplicate_extras"
    )) or provider.get("conflict_dates") != []:
        return None
    n = provider.get("physical_rows")
    bounds = provider.get("scope", [])
    if not n or len(bounds) != 2 or provider.get("distinct_dates") != n:
        return None
    files = {}
    for name in declared:
        path = (workspace / name).resolve()
        if not path.is_relative_to(workspace) or path.suffix.lower() != ".csv" or not path.is_file():
            continue
        role = next((role for role in ("raw", "final", "isolated")
                     if re.search(rf"(?:^|[_ .-]){role}(?:[_ .-]|$)", path.name, re.I)), None)
        if not role:
            continue
        if role in files or path.stat().st_size > 2_000_000:
            return None
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        dates = [row.get("date", "") for row in rows]
        if role != "isolated" and any(not re.fullmatch(r"20\d{2}-\d{2}-\d{2}", date or "") for date in dates):
            return None
        files[role] = dates
    if set(files) != {"raw", "final", "isolated"} or files["isolated"]:
        return None
    raw = files["raw"]
    start, end = bounds
    window_days = {date for date in raw if start <= date <= end}
    final_days = [date for date in files["final"] if start <= date <= end]
    plain = narrative.replace("*", "")
    if (len(window_days) != n or len(final_days) != n or set(final_days) != window_days
            or len(set(raw)) != len(raw) or not set(files["final"]) <= set(raw)
            or not re.search(rf"原始\s*{len(raw)}\s*行\s*(?:→|->)\s*有效\s*{len(raw)}\s*行", plain)
            or not re.search(rf"{n}\s*日观察窗内有效记录\s*{n}\s*行", plain)):
        return None
    warmup_days = sum(date < start for date in files["final"])
    return {"evidence": f"D/M: 原始表 {len(raw)} 条日期记录，观察窗内原表及最终表均为 {n} 条同日期记录；"
                        "隔离表为空。报告已分别说明清洗前后总条数及观察窗条数。",
            "warmup_days": warmup_days,
            "reports_warmup_days": bool(re.search(rf"{warmup_days}\s*(?:个交易日可用于\s*MA20\s*预热|行预热)", plain))}


def apply_qc_observations(judgement, plan, findings):
    """Route verified defects independently of impression-based model grading."""
    owners = {row["check_id"]: row["item_id"] for row in plan}
    reports = []
    matched = defaultdict(list)
    for finding in findings:
        target = owners.get(finding["check_id"])
        if target in judgement["items"]:
            matched[target].append(finding)
    for target, hits in matched.items():
        previous = judgement["items"][target]
        verified = " ".join(dict.fromkeys(hit["evidence"] for hit in hits))
        dedicated_check = [row["check_id"] for row in plan if row["item_id"] == target] == ["daily_label_color"]
        local_color = dedicated_check and all(hit.get("calibrated_partial") for hit in hits) and not previous.get("impact")
        rating = "fail" if any(hit["rating"] == "fail" for hit in hits) or (previous["rating"] == "fail" and not local_color) else "partial"
        # Retain an already assigned cap or an existing stricter failure.
        if previous["rating"] == rating and previous.get("impact"):
            verified = previous["evidence"] + " " + verified
        judgement["items"][target] = {"rating": rating, "evidence": verified}
        if rating == "fail" and previous.get("impact"):
            judgement["items"][target]["impact"] = previous["impact"]
        for hit in hits:
            reports.append({**hit, "item_id": target, "prior_rating": previous["rating"], "rating_applied": rating})
    return reports


def apply_qc_roots(judgement, findings, observations):
    """Avoid counting the same proven measurement in an additional result or visual item."""
    edits = []
    volume_root = next((row["item_id"] for row in observations if row["check_id"] == "volume_share_unit"), None)
    hover_root = next((row["item_id"] for row in observations if row["check_id"] == "hover"), None)
    items = judgement["items"]
    adjustment_claims = defaultdict(list)
    ratio_roots = {row["item_id"]: re.search(r"标成 (\d+\.\d+)",row["evidence"])[1]
                   for row in observations if row.get("fact_kind")=="adjustment_ratio_claim"
                   and re.search(r"标成 (\d+\.\d+)",row["evidence"])}
    for row in observations:
        if row["check_id"] == "cross_delivery_adjustment" and "claimed_date" in row:
            adjustment_claims[row["item_id"]].append(row)
    boundary = next((fact for fact in findings if fact["kind"] == "adjustment_boundary"), None)
    boundary_root = next((item_id for item_id, item in items.items()
                          if boundary and item["evidence"] == boundary["evidence"]), None)
    rounding_root = next((item["root"] for item in items.values()
                          if item["rating"] == "blocked_by_root" and "首日提前舍入同源" in item["evidence"]), None)
    rounding = {fact["kind"]: fact for fact in findings if fact["kind"] in {"ma_precision", "ma_end_precision"}}
    for item_id, item in items.items():
        if item["rating"] not in {"partial", "fail"} or item.get("impact"):
            continue
        evidence = item["evidence"]
        root = None
        for doc_owner, owner_claims in adjustment_claims.items():
            if (doc_owner != item_id and not boundary_root and items[doc_owner]["rating"] in {"partial", "fail"}
                    and re.search(r"因子.{0,5}(?:变更|切换|日期)|除权除息日", evidence)
                    and any(all(day in evidence or day[5:] in evidence
                                for day in (claim["claimed_date"], claim["reference_date"])) for claim in owner_claims)
                    and not re.search(r"另外|还有|缺(?:失|少)|报价不符|因子.{0,4}倒置", evidence)):
                root = doc_owner
        for ratio_owner, reported_ratio in ratio_roots.items():
            if (ratio_owner!=item_id and reported_ratio in evidence and re.search(r"复权|因子|比例",evidence)
                    and not re.search(r"另(?:外|有)|还有|万手|缺(?:失|少)|行情.{0,12}明显错",evidence)):
                root=ratio_owner
        if volume_root and item_id != volume_root:
            same_unit = re.search(r"万手", evidence) and re.search(r"单位(?:为|应为)股|要求.{0,12}为股|题设.{0,12}为股|而非(?:万)?股|题设.{0,5}股.{0,6}不符", evidence)
            has_other_issue = re.search(
                r"另(?:外|有)|还有|也(?:有|存在)|缺(?:失|少)|截断|错误计算|舍入|重叠|遮挡|不一致.{0,6}(?:颜色|日期)", evidence
            )
            if same_unit and not has_other_issue:
                root = volume_root
        if (hover_root and item_id != hover_root
                and re.search(r"(?:浮窗|悬停).{0,22}(?:没|未|缺|只|仅).{0,14}(?:手数|股)", evidence)
                and not re.search(r"另外|还有|错位|重叠|蜡烛.{0,6}裁切|(?:副图|表格).{0,25}万手", evidence)):
            root = hover_root
        if rounding_root and item_id != rounding_root and len(rounding) == 2:
            measurements = {value.lstrip("+−-") for value in re.findall(r"[+−-]?\d+\.\d+", evidence)}
            verified_values = {value.lstrip("+−-") for fact in rounding.values()
                               for value in re.findall(r"[+−-]?\d+\.\d+", fact["evidence"])}
            measurements &= verified_values
            if (len(measurements) >= 3 and re.search(r"精度|舍入", evidence)
                    and not re.search(r"另(?:外|有)|还有|也(?:有|存在)|缺(?:失|少)|窗口不足|遮挡|错位", evidence)):
                root = rounding_root
        claims = adjustment_claims.get(item_id, [])
        if boundary_root and item_id != boundary_root and claims and all(
            (claim["symbol"], claim["reference_date"], claim["claimed_date"]) ==
            (boundary["symbol"], boundary["boundary_date"], boundary["first_correct_date"]) for claim in claims
        ):
            root = boundary_root
        if root:
            edits.append({"id": item_id, "from": item["rating"], "why": "verified discrepancy already assigned to " + root})
            items[item_id] = {"rating": "blocked_by_root", "root": root, "evidence": evidence}
    return edits


def screenshot_qc_findings(screenshots, query):
    findings = []
    pct_palette = "green" if re.search(r"绿涨.{0,3}红跌|红跌.{0,3}绿涨", query) else (
        "red" if re.search(r"红涨.{0,3}绿跌|绿跌.{0,3}红涨", query) else None
    )
    for shot in screenshots:
        marks = [mark for mark in shot.get("qc_geometry", [])
                 if mark.get("label_role") != "axis_value" or shot["state"] in {"default", "narrow", "month", "auxiliary"}]
        if marks:
            details = "、".join(f"“{mark['label']}”" + (
                "为实际绘出的占位字样或源码" if mark["kind"] == "rendered_text_defect"
                else f"与“{mark['other']}”文字重叠约 {mark['portion']:.0%}" if mark["kind"] == "text_overlap"
                else f"越过边界 {mark['pixels']}px" if "pixels" in mark
                else f"被后绘图形覆盖约 {mark['portion']:.0%}"
            ) for mark in marks[:3])
            findings.append({"check_id": "axis_overlays", "rating": "partial",
                             "evidence": f"B/{shot['id']}: {shot['state']}（{shot['viewport']['width']}px）{details}。"})
        invisible = shot.get("qc_same_label_color") or []
        if invisible:
            findings.append({"check_id": "axis_overlays", "rating": "fail",
                             "evidence": f"B/{shot['id']}: 图内极值标注与框底同色，文字不可读（{invisible[0]['label']}）。"})
        if not pct_palette:
            continue
        observed_labels = shot.get("qc_daily_labels", [])
        wrong = [label for label in observed_labels
                 if (label["color"] == pct_palette) != label["label"].startswith("+")]
        if wrong:
            details = "、".join(f"{x['tick'] or '横坐标 '+str(x['x'])} 的 {x['label']}"
                              f"显示为{'绿' if x['color']=='green' else '红'}色" for x in wrong[:4])
            findings.append({"check_id": "daily_label_color", "rating": "partial",
                             "calibrated_partial": len(wrong) < len(observed_labels),
                             "evidence": f"B/{shot['id']}: {len(observed_labels)} 个可辨识日涨跌幅标签中，"
                                         f"{len(wrong)} 个颜色与自身正负相反，{details}。"})
    return findings

# Page coordinates in CSS pixels, including HiDPI canvas and SVG.
# Keep the raw observations separate from any reference labels.
CHART_TEXT = r"""() => {
  const rows=[];
  for(const el of document.querySelectorAll('canvas,svg')){
    const b=el.getBoundingClientRect();
    if(b.width<220||b.height<88||!el.checkVisibility({opacityProperty:true,visibilityProperty:true}))continue;
    const box=[b.left,b.top,b.right,b.bottom], texts=[];
    const add=(s,l,t,r,d)=>{
      if(s && s.length<100 && r>l && d>t && r>0 && d>0 && l<innerWidth && t<innerHeight
         && l<b.right && r>b.left && t<b.bottom && d>b.top)
         texts.push([s.trim(),...[l,t,r,d].map(Math.round)]);
    };
    if(el.tagName==='CANVAS'){
      let sx=b.width/el.width,sy=b.height/el.height;
      for(const a of window.__klineQcPaint?.get(el)||[]){
        if(a.kind!=='text'||a.alpha<0.5)continue;
        let [x,y,r,d]=a.box;
        add(a.caption,b.x+x*sx,b.y+y*sy,b.x+r*sx,b.y+d*sy);
      }
    }else for(const e of el.querySelectorAll('text')){
      if(!e.checkVisibility({opacityProperty:true,visibilityProperty:true}))continue;
      let r=e.getBoundingClientRect();
      add(e.textContent,r.left,r.top,r.right,r.bottom);
    }
    rows.push({box:box.map(Math.round),texts:texts.slice(-400)});
    if(rows.length>=8)break;
  }
  return rows;
}"""


DATE_LABEL = re.compile(r'(?:\d{4}年?|\d{1,2}月|20\d{2}[-/]\d{1,2}|(?:\d{2}(?:\d{2})?[-/])?\d{1,2}[-/]\d{1,2}(?:[（(](?:周|星期)?[一二三四五六日天][）)])?)')

def axis_collisions(charts):
    """Suggest visible axis conflicts for screenshot review, never auto-deduct."""
    from itertools import combinations
    number = re.compile(r'[+−-]?\d+(?:\.\d+)?(?:万|亿|%|[MK])?')
    date_label = DATE_LABEL
    for chart in charts:
        left, _, right, _ = chart['box']
        width = right-left
        texts = [t for t in chart['texts'] if number.fullmatch(t[0]) or date_label.fullmatch(t[0])]
        for a,b in combinations(texts,2):
            if a[0]==b[0]:
                continue
            dx = min(a[3],b[3])-max(a[1],b[1])
            dy = min(a[4],b[4])-max(a[2],b[2])
            if min(dx,dy)<=3:
                continue
            dates = all(date_label.fullmatch(t[0]) for t in (a,b))
            if not dates and min(abs(a[1]-left),abs(a[3]-right))>width*.16:
                continue
            yield dict(kind='axis_collision',labels=[a,b],overlap_px=[dx,dy])

# Only collect short visible date tokens. Text nodes avoid counting parents twice.
DOM_DATES = r"""() => {
 const out=[], walk=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
 for(let n, i=0;(n=walk.nextNode()) && i++<8000;){
   let e=n.parentElement;
   if(!e || e.closest('script,style,svg,canvas') || n.length>250 ||
      !e.checkVisibility({opacityProperty:true,visibilityProperty:true}))continue;
   for(let m of n.data.matchAll(/(?:20\d\d[-/年])?\d{1,2}[-/月]\d{1,2}日?/g)){
     let range=document.createRange();
     range.setStart(n,m.index);range.setEnd(n,m.index+m[0].length);
     let r=range.getBoundingClientRect();
     if(r.width && r.height && r.x>=0 && r.right<=innerWidth && r.y>=0 && r.bottom<=innerHeight)
       out.push([m[0],...[r.left,r.top,r.right,r.bottom].map(Math.round)]);
   }
   if(out.length>=80)break;
 }
 return out;
}"""


def dynamic_dates(charts, dom):
    """Use complete dates only. Keep distinct physical positions, not DOM ancestors."""
    rows = [t for chart in charts for t in chart['texts']] + dom
    return [t for t in rows if re.fullmatch(r'20\d\d[-/]\d{1,2}[-/]\d{1,2}',t[0])][:200]


def repeated_date(rest, first, second):
    """Require the same date in three distinct positions on BOTH changed hovers."""
    def positions(rows, other):
        result={}
        for t in rows:
            if t in rest or t in other:
                continue
            key=t[0].replace('/','-')
            boxes=result.setdefault(key,[])
            if not any(min(t[3],b[2])>max(t[1],b[0]) and
                       min(t[4],b[3])>max(t[2],b[1]) for b in boxes):
                boxes.append(t[1:])
        return {k:v for k,v in result.items() if len(v)>=3}
    a,b=positions(first,second),positions(second,first)
    if len(a)==len(b)==1 and a.keys()!=b.keys():
        return dict(kind='duplicate_dynamic_date', observations=[a,b],risk=True)

SLIDER_HANDLES = """() => {
  const results=[];
  if(!window.echarts?.getInstanceByDom)return results;
  for(let el of document.querySelectorAll('[_echarts_instance_]')){
    const chart=echarts.getInstanceByDom(el), r=el.getBoundingClientRect();
    if(!chart || r.width<220 || r.height<88)continue;
    chart.getModel().eachComponent('dataZoom',z=>{
      if(z.subType!=='slider'||z.get('show')===false)return;
      const v=chart.getViewOfComponentModel(z);
      const matrix=(v?._sliderGroup||v?._displayables?.sliderGroup)?.transform;
      if(!matrix||!v._size||!v._handleEnds||Math.abs(matrix[0])<.1)return;
      const [a,b,c,d,x,y]=matrix,[w,h]=v._size;
      const point=t=>Math.round(r.left+x+a*t+c*h/2);
      results.push({y:Math.round(r.top+y+d*h/2),ends:v._handleEnds.map(point),
                    targets:[point(0),point(w)],width:r.width});
    });
  }
  return results.sort((a,b)=>b.width-a.width);
}"""


def clipped_dates(charts):
    for chart in charts:
        l,_,r,_=chart['box']
        for text,x,y,end,bottom in chart['texts']:
            if (DATE_LABEL.fullmatch(text)
                    and max(l-x,end-r)>=4 and end>l and x<r):
                yield dict(kind='date_clip',text=text,box=[x,y,end,bottom],
                           chart=chart['box'],pixels=max(l-x,end-r))
