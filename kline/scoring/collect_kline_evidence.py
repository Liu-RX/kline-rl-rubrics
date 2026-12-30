"""Capture read-only browser and frozen market-source evidence for K-line rollouts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import tempfile

from playwright.sync_api import Error as PlaywrightError, sync_playwright
from kline.generation.generate_kline_rubrics import write_file
from kline.generation.generate_kline_rubrics_llm import PRICE_EXPORT
from kline.scoring.kline_qc_evidence import CANVAS_QUALITY_HOOK, market_factor_transitions
from kline.legacy.kline_visual_review import QUOTE_MODES, capture_visual_states, settle


FIELDS = dict(o="ths_open_price_stock", h="ths_high_price_stock", l="ths_low_stock",
              c="ths_close_price_stock", v="ths_vol_stock", f="ths_af_stock", a="ths_amt_stock")
DATE = r"20\d{2}-\d{2}-\d{2}"
STATE = r"""() => {
  const plots=[...document.querySelectorAll('canvas,svg')].filter(e=>{const r=e.getBoundingClientRect();return r.width>=220 && r.height>=88 && getComputedStyle(e).visibility!=='hidden';});
  let hashes=[];
  for(const p of plots){try{let s=p.tagName==='CANVAS'?p.toDataURL():p.innerHTML;
   let n=0; for(let k=0;k<s.length;k+=Math.max(1,Math.floor(s.length/2500)))n=(Math.imul(31,n)+s.charCodeAt(k))|0;
   let variety;
   if(p.tagName==='CANVAS'){const d=p.getContext('2d')?.getImageData(0,0,p.width,p.height).data;
    if(d){const c=new Set(); const jump=4*Math.max(1,Math.floor(d.length/6000));for(let i=0;i<d.length;i+=jump)c.add(d[i]+','+d[i+1]+','+d[i+2]+','+d[i+3]);variety=c.size;}
   }else{variety=p.querySelectorAll('path,rect,line,polyline').length;}
   hashes.push([p.id,p.tagName,n,variety]);}catch{}}
  const tables=[...document.querySelectorAll('table')].map(t=>{
    const r=[...t.rows].filter(x=>x.getClientRects().length);
    return [r.length,r[0]?.innerText.slice(0,220),r[1]?.innerText.slice(0,215),r.at(-1)?.innerText.slice(0,215),r[Math.floor(r.length/2)]?.innerText.slice(0,215)];
  });
  const text=document.body.innerText.split('\n').map(x=>x.trim()).filter(Boolean);
  const decisive=text.filter(x=>!x.includes('\t')&&x.length<220&&/收益|回撤|涨跌幅|复权|MA20|乖离|停牌|零成交|隔离|异常|预热|股息|盘中|年化|有效交易/.test(x)).slice(0,34);
  return {hashes,tables,header:text.filter(x=>!x.includes('\t')).slice(0,50).join('\n').slice(0,2100),
     decisive: decisive.join('\n').slice(0,1100)};
}"""
HOVER = r"""() => [...document.querySelectorAll('div,span,foreignObject,[role="tooltip"]')].filter(x=>{
  if(x.childElementCount>30 || !x.getClientRects().length)return false;
  const t=x.innerText||x.textContent||''; const s=getComputedStyle(x);
  const fields=[/开|\bOpen\b/i,/高|\bHigh\b/i,/低|\bLow\b/i,/收|\bClose\b/i,/量|\bVolume\b/i];
  const quotes=fields.filter(field=>field.test(t)).length;
  return t.length>18 && t.length<550 && /(?:\d{1,2}[-/]\d{1,2}|\d{1,2}月\d{1,2}日)/.test(t) && quotes>=3 &&
         (['absolute','fixed'].includes(s.position)||/tip/i.test(x.id+' '+x.className)||x.getAttribute('role')==='tooltip');
}).slice(0,4).map(x=>{const r=x.getBoundingClientRect();let clipping=Math.max(0,-r.left,r.right-innerWidth,-r.top,r.bottom-innerHeight);
 for(let p=x.parentElement;p;p=p.parentElement){const s=getComputedStyle(p),b=p.getBoundingClientRect();
   if(['hidden','clip'].includes(s.overflowX))clipping=Math.max(clipping,b.left-r.left,r.right-b.right);
   if(['hidden','clip'].includes(s.overflowY))clipping=Math.max(clipping,b.top-r.top,r.bottom-b.bottom);}
 return [x.innerText.slice(0,350),Math.round(clipping)];
})"""

CANVAS_AUDIT = r"""() => {
  const P=CanvasRenderingContext2D.prototype;
  const path=new WeakMap(), painted=new WeakMap(), hits=new Map(), labels=new WeakMap();
  const drawText=new WeakMap();
  const vertices=new WeakMap(), guides=new WeakMap();
  window.__klineCrosshairGuides=guides;
  window.__klineCanvasAudit=hits;
  window.__klinePlotLabels=labels;
  window.__klineDrawText=drawText;
  function replace(k,f){const real=P[k];if(typeof real==='function')P[k]=function(...a){f(this,a);return real.apply(this,a);};}
""" + CANVAS_QUALITY_HOOK + r"""
  const cornerPaths=new WeakMap();
  replace('beginPath',(ctx)=>{path.delete(ctx); vertices.delete(ctx); cornerPaths.delete(ctx);});
  replace('moveTo',(ctx,a)=>{
    vertices.set(ctx,[a]);
    cornerPaths.set(ctx,{start:a,corners:[],closed:false,transform:ctx.getTransform().toString()});
  });
  replace('lineTo',(ctx,a)=>{
    const saved=vertices.get(ctx);if(saved&&saved.length<3)saved.push(a);
    cornerPaths.delete(ctx);
  });
  replace('arcTo',(ctx,a)=>{
    const saved=cornerPaths.get(ctx);
    if(saved&&saved.transform===ctx.getTransform().toString()&&saved.corners.length<5)saved.corners.push(a);
    else cornerPaths.delete(ctx);
  });
  for(const method of ['arc','ellipse','quadraticCurveTo','bezierCurveTo']){
    replace(method,ctx=>cornerPaths.delete(ctx));
  }
  replace('closePath',ctx=>{const saved=cornerPaths.get(ctx);if(saved)saved.closed=true;});
  function roundedRectInterior(ctx){
    const p=cornerPaths.get(ctx);
    if(!p?.closed||p.corners.length!==4||p.transform!==ctx.getTransform().toString())return null;
    const xs=p.corners.map(a=>a[0]), ys=p.corners.map(a=>a[1]);
    const left=Math.min(...xs),right=Math.max(...xs),top=Math.min(...ys),bottom=Math.max(...ys);
    if(right<=left||bottom<=top||new Set(xs).size!==2||new Set(ys).size!==2||
       new Set(p.corners.map(a=>a.slice(0,2).join(','))).size!==4)return null;
    for(let i=0;i<4;i++){
      const a=p.corners[i], next=p.corners[(i+1)%4];
      if((a[0]===next[0])===(a[1]===next[1])||a[2]!==next[0]||a[3]!==next[1]||a[4]<0)return null;
    }
    const radius=Math.max(...p.corners.map(a=>a[4]));
    if(!Number.isFinite(radius)||right-left<=2*radius||bottom-top<=2*radius)return null;
    return [left+radius,top,right-left-2*radius,bottom-top];
  }
  replace('stroke',(ctx)=>{
    const points=vertices.get(ctx), el=ctx.canvas;
    if(points?.length!==2 || !ctx.getLineDash().length)return;
    const [a,b]=points.map(([x,y])=>ctx.getTransform().transformPoint({x,y}));
    if(Math.abs(a.x-b.x)>1 || Math.abs(b.y-a.y)<el.height*.45)return;
    if(!guides.has(el))guides.set(el,[]);
    const lines=guides.get(el);
    if(lines.length<40)lines.push([a.x/el.width,Math.min(a.y,b.y)/el.height,Math.max(a.y,b.y)/el.height]);
  });
  for (const method of ['rect','roundRect']) replace(method,(ctx,a)=>path.set(ctx,a.slice(0,4)));
  replace('fill',(ctx)=>{const explicit=path.get(ctx); if(explicit)painted.set(ctx,[explicit,ctx.fillStyle]);
    recordQuality(ctx,'fill',explicit||roundedRectInterior(ctx));});
  replace('fillRect',(ctx,a)=>{painted.set(ctx,[a.slice(0,4),ctx.fillStyle]); recordQuality(ctx,'fill',a.slice(0,4));});
  replace('clearRect',(ctx,a)=>{
    if (a[0]===0 && a[1]===0) { labels.delete(ctx.canvas); drawText.delete(ctx.canvas); guides.delete(ctx.canvas); qcPaint.delete(ctx.canvas); }
  });
  replace('fillText',(ctx,a)=>{
    const [t,x,y]=a, entry=painted.get(ctx);
    if(typeof t==='string' && t.trim()){
      const point=ctx.getTransform().transformPoint({x,y});
      if(!drawText.has(ctx.canvas))drawText.set(ctx.canvas,[]);
      const text=drawText.get(ctx.canvas);
      if(text.length<320)text.push([t.slice(0,180),point.x,point.y]);
      const m=ctx.measureText(t);
      recordQuality(ctx,'text',[x-m.actualBoundingBoxLeft,y-m.actualBoundingBoxAscent,
        m.actualBoundingBoxLeft+m.actualBoundingBoxRight,m.actualBoundingBoxAscent+m.actualBoundingBoxDescent],t.slice(0,100));
    }
    if(typeof t==='string' && /^(?:20\d\d[-/])?\d{1,2}[-/]\d{2}$|^[①②③]$/.test(t)){
      const transform=ctx.getTransform();
      const point=transform.transformPoint({x,y});
      if(!labels.has(ctx.canvas)) labels.set(ctx.canvas,new Map());
      labels.get(ctx.canvas).set(t,[point.x/ctx.canvas.width,point.y/ctx.canvas.height]);
    }
    if(!entry||typeof t!=='string'||!/(最高|最低|高点|低点|High|Low)/i.test(t))return;
    const [[l,g,w,h],bg]=entry;
    if(typeof bg==='string'&&bg===ctx.fillStyle&&x>=l&&x<=l+w&&y>=g&&y<=g+h&&w>=18&&h>=12){
      hits.set(t.slice(0,48),{label:t.slice(0,48),same_fill_as_background:bg,bbox:[l,g,w,h].map(Math.round)});
    }
  });
}"""

CANVAS_HOVER = r"""canvas => {
  const text=window.__klineDrawText?.get(canvas)||[];
  const field=/^(?:开(?:盘(?:价)?)?|最高(?:价)?|高|最低(?:价)?|低|收(?:盘(?:价)?)?|成交量|量|手数|昨收|前收|涨跌(?:幅|额)?|成交额|MA\s*\d+|形态|Open|High|Low|Close|Volume)(?:\s|[:：]|$)/i;
  for(let i=0;i<text.length;i++){
    const [caption,x,y]=text[i];
    if(!/^(?:<b>)?20\d\d[-/]\d\d[-/]\d\d(?:<\/b>)?$/.test(caption.trim()))continue;
    const lines=[];
    for(let j=i+1;j<text.length && j<i+45;j++){
      const [drawn,newX,newY]=text[j];
      if(Math.abs(newX-x)>canvas.width*.24 || newY<=y || newY-y>canvas.height*.75 || !field.test(drawn))continue;
      const next=text[j+1];
      const sameRow=next && Math.abs(next[2]-newY)<1 && Math.abs(next[1]-x)<canvas.width*.24 && !field.test(next[0]);
      lines.push(sameRow?drawn+' '+next[0]:drawn);
    }
    if(lines.length>=4)return [[caption+'\n'+lines.join('\n'),null]];
  }
  return [];
}"""

PLOT_STATE = r"""canvas => {
  const ctx=canvas.getContext('2d');
  let painted=0, size=0;
  if(ctx){
    const pixels=ctx.getImageData(0,0,canvas.width,canvas.height).data;
    const stride=4*Math.max(1,Math.floor(pixels.length/4/12000));
    for(let i=3;i<pixels.length;i+=stride){painted+=Number(pixels[i]>0);size++;}
  }
  const labels=[...(window.__klinePlotLabels?.get(canvas) || [])];
  const dateRows = new Map();
  for(const [text,[x,y]] of labels){
    if(/[①②③]/.test(text))continue;
    const key=Math.round(y*64);
    if(!dateRows.has(key))dateRows.set(key,[]);
    dateRows.get(key).push([x,text]);
  }
  const axis=[...dateRows.values()].sort((a,b)=>b.length-a.length)[0]||[];
  return {painted_samples:painted,sample_size:size,
    axis_dates:axis.sort((a,b)=>a[0]-b[0]).map(pair=>pair[1]),
    marker_positions:labels.filter(([t])=>/[①②③]/.test(t))};
}"""


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def inside(root, relative):
    root = root.resolve()
    loc = (root / relative).resolve()
    if not loc.is_relative_to(root):
        raise ValueError("path outside workspace")
    return loc


def scope(query_id, query, rows):
    dates = list(dict.fromkeys(re.findall(DATE, query)))
    if query_id == "kline_extra_K03":
        return "2026-03-20", "2026-03-31"
    if query_id == "kline_extra_K04":
        return "2026-02-24", "2026-04-09"
    if query_id == "kline_extra_K10":
        end = dates[0]
        ds = sorted(d for d in rows if d <= end and rows[d].get("c") is not None)
        return (ds[-60] if len(ds) >= 60 else ds[0], end) if ds else ("", end)
    return (dates[0], dates[1]) if len(dates) >= 2 else ("", "9999")


def adjustment_anchor(query, end):
    explicit=re.search(r"前复权以\s*(20\d{2}-\d{2}-\d{2})\s*为基准",query)
    return explicit[1] if explicit else end


@lru_cache(maxsize=64)
def peer_anchor_factors(dataset, query_id, anchor):
    records={}
    for run in read(dataset/"index.json"):
        if run["query_id"]!=query_id:
            continue
        workspace=inside(dataset,run["path"])/"workspace"
        for path in (workspace/"tool_evidence").glob("ifind_query-*.json"):
            try:
                raw=path.read_bytes()
                response=json.loads(raw.decode("utf-8-sig"))
            except (OSError,ValueError):
                continue
            if not isinstance(response,dict) or response.get("errorcode",0)!=0:
                continue
            for table in response.get("tables",[]):
                dates=table.get("time") or []
                vals=table.get("table",{}).get(FIELDS["f"],[])
                if not isinstance(vals,list) or not isinstance(dates,list) or anchor not in dates:
                    continue
                value=next((f for d,f in zip(dates,vals) if d==anchor),None)
                if type(value) in (int,float) and value>0 and table.get("thscode"):
                    records.setdefault(table["thscode"],[]).append(
                        {"run_id":run["run_id"],"file":path.name,"date":anchor,
                         "value":value,"sha256":hashlib.sha256(raw).hexdigest()})
    return records


def values_and_provenance(workspace, query, query_id, selected_windows=(), weekly_hover_dates=(),
                          hover_days=(), declared=(), peer_source=None):
    symbols = {}
    logs = []
    raw_sources = []
    for f in sorted((workspace / "tool_evidence").glob("*.json")):
        try:
            j = read(f)
        except (OSError, ValueError):
            continue
        if not isinstance(j, dict) or not isinstance(j.get("tables"), list) or j.get("errorcode", 0) != 0:
            continue
        for t in j["tables"]:
            if not isinstance(t, dict) or not isinstance(t.get("table"), dict):
                continue
            dates = t.get("time") or []
            fields = t["table"]
            symbol = t.get("thscode") or "unspecified"
            if not isinstance(symbol, str) or not isinstance(dates, list):
                continue
            vals = symbols.setdefault(symbol, {})
            known = [*FIELDS.items()]
            preclose = next((k for k in fields if re.search("pre_?close|previous_close", k, re.I)), None)
            if preclose:
                known.append(("prev", preclose))
            for short, k in known:
                cells = fields.get(k)
                if not isinstance(cells, list):
                    continue
                for day, value in zip(dates, cells):
                    if isinstance(day, str) and re.fullmatch(DATE, day) and isinstance(value, (int, float)):
                        vals.setdefault(day, {})[short] = value
            if query_id == "kline_extra_K10" and all(isinstance(fields.get(FIELDS[k]),list) for k in "ohlcv"):
                raw_sources.append((f.name,symbol,list(zip(dates,*(fields[FIELDS[k]] for k in "ohlcv")))))
            logs.append({"file": f.name, "symbol": symbol, "rows": len(dates), "fields": sorted(fields),
                         "range": [dates[0], dates[-1]] if dates else [],
                         "cache_time": str((j.get("_rollcraft_cache") or {}).get("fetched_at", ""))})
    peer_anchors={}
    if peer_source and "前复权" in query:
        dataset,run_id=peer_source
        for symbol,rows in symbols.items():
            if not rows:
                continue
            anchor=adjustment_anchor(query,scope(query_id,query,rows)[1])
            if not re.fullmatch(DATE,anchor) or rows.get(anchor,{}).get("f"):
                continue
            peers=[x for x in peer_anchor_factors(dataset,query_id,anchor).get(symbol,[]) if x["run_id"]!=run_id]
            if len({x["run_id"] for x in peers})>=2 and len({x["value"] for x in peers})==1:
                rows.setdefault(anchor,{})["f"]=peers[0]["value"]
                peer_anchors[symbol]=peers[:4]
    out = {"source_files": logs[:12], "recomputations": {
        symbol: recompute(rows, query_id, query, hover_days) for symbol, rows in symbols.items() if rows
    }, "limits": "独立读取候选留存的供应商响应进行复算；同源校验不等于交易所原文或日历已独立核实。"}
    if peer_anchors:
        out["peer_anchor_references"]=peer_anchors
    if "公开网页" in query:
        pages=[]
        for file in (workspace/"tool_evidence").glob("web_read-*.json"):
            try:
                page=read(file)
                text=page.get("text","")
                candidates=[line for line in text.splitlines()
                            if re.search(r"20\d{2}[-/]\d{1,2}[-/]\d{1,2}",line)
                            and len(re.findall(r"\b\d+\.\d+\b",line))>=3]
                url=page.get("resolved_url") or page.get("url")
                if len(candidates)>=2 and isinstance(url,str) and url.startswith(("https://","http://")):
                    pages.append({"url":url,"rows_sample":candidates[:3]})
            except (OSError,ValueError,AttributeError,TypeError):
                continue
        out["public_quote_pages"]=pages
    out["delivered_adjustment_checks"]=compare_delivered_adjustment(workspace,declared,out,query)
    if selected_windows:
        observations=[]
        for symbol, reference in out["recomputations"].items():
            anchor_factor=reference.get("anchor_factor")
            discrepancies=[r for r in out["delivered_adjustment_checks"] if r["symbol"]==symbol]
            inverse_series=sum(r["kind"]=="inverse" for r in discrepancies)>=2
            stale=[r for r in discrepancies if r["kind"]=="stale_boundary_factor"]
            stale=stale[0] if len(stale)==1 and len(discrepancies)==1 else None
            for start,end in selected_windows:
                series=[(d,r) for d,r in sorted(symbols[symbol].items()) if start<=d<=end and "c" in r]
                adjusted=reference.get("basis")=="anchor_adjusted"
                if (not series or series[0][0]!=start or series[-1][0]!=end
                    or not all(all(k in r for k in "hlv") and (not adjusted or r.get("f")) for _,r in series)):
                    continue
                def extrema(factor):
                    return [round(fn(r[field]*factor(d,r) for d,r in series),7)
                            for fn,field in ((max,"h"),(min,"l"))]
                row={"symbol":symbol,"range":[start,end],"days":len(series),
                     "volume_shares":sum(r["v"] for _,r in series),
                     "max_volume_day":max(series,key=lambda x:x[1]["v"])[0],
                     "peak":extrema(lambda d,r:r["f"]/anchor_factor if adjusted else 1),
                     "price_basis":reference["basis"]}
                if adjusted and inverse_series:
                    row["factor_error_peak"]=extrema(lambda d,r:anchor_factor/r["f"])
                elif adjusted and stale and start<=stale["date"]<=end:
                    row["factor_error_peak"]=extrema(lambda d,r:(stale["old_factor"] if d==stale["date"] else r["f"])/anchor_factor)
                observations.append(row)
        out["selected_windows"]=observations
    if weekly_hover_dates and "周线" in query and "聚合" in query:
        out["weekly_ohlcv"]={}
        for symbol,reference in out["recomputations"].items():
            start,end=reference.get("window",("", ""))
            factor=reference.get("anchor_factor")
            adjusted=reference.get("basis")=="anchor_adjusted"
            if adjusted and not factor:
                continue
            week_keys={date.fromisoformat(d).isocalendar()[:2] for d in weekly_hover_dates}
            weeks={}
            for d,r in sorted(symbols[symbol].items()):
                if start<=d<=end and all(k in r for k in "ohlcv") and (not adjusted or r.get("f")):
                    key=date.fromisoformat(d).isocalendar()[:2]
                    if key in week_keys:
                        scale=r["f"]/factor if adjusted else 1
                        weeks.setdefault(key,[]).append((d,*[r[k]*scale for k in "ohlc"],r["v"]))
            out["weekly_ohlcv"][symbol]=[{"first":w[0][0],"last":w[-1][0],"days":len(w),
                "open":round(w[0][1],7),"high":round(max(row[2] for row in w),7),
                "low":round(min(row[3] for row in w),7),"close":round(w[-1][4],7),"volume_shares":sum(row[5] for row in w)}
                for w in weeks.values()]
    if query_id=="kline_extra_K04":
        out["confirmed_corporate_actions"] = {
            "status": "issuer dividend history checked",
            "ex_date": "2026-02-27",
            "cash_usd_per_share": 0.6232,
            "url": "https://www.investor.nexteraenergy.com/stock-information/dividend-history",
        }
    if raw_sources:
        f,symbol,physical=max(raw_sources,key=lambda r:len(r[2]))
        start,end=scope(query_id,query,symbols[symbol])
        selected=[r for r in physical if isinstance(r[0],str) and start<=r[0]<=end]
        groups={}
        for row in selected:
            groups.setdefault(row[0],[]).append(row)
        malformed=0; bad_ohlc=0; negative=0; zero=0; union=0
        for day,o,h,l,c,v in selected:
            valid=all(type(x) in (int,float) for x in (o,h,l,c,v))
            malformed+=not valid
            ohlc=bool(valid and (l>min(o,c)+1e-6 or h<max(o,c)-1e-6))
            neg=bool(valid and v<0); z=bool(valid and v==0)
            bad_ohlc+=ohlc; negative+=neg; zero+=z
            conflict=len(set(groups[day]))>1
            union+=bool(not valid or ohlc or neg or z or conflict)
        out["raw_window_checks"]={"file":f,"scope":[start,end],"physical_rows":len(selected),
                                  "distinct_dates":len(groups),"non_numeric":malformed,
                                  "ohlc_violations":bad_ohlc,"negative_volume":negative,"zero_volume":zero,
                                  "identical_duplicate_extras":len(selected)-len(set(selected)),
                                  "conflict_dates":[k for k,v in groups.items() if len(set(v))>1],
                                  "unique_flagged_physical_rows_excluding_exact_duplicate_extras":union,
                                  "limit":"Longest complete frozen OHLCV response; cross-source conflicts not asserted."}
    return out


def summarize_stats(series):
    first, last = series[0][1], series[-1][1]
    peak = first
    best = 0.0
    peak_day = series[0][0]
    pair = None
    for day, val in series:
        if val > peak:
            peak, peak_day = val, day
        loss = (peak-val)/peak if peak else 0
        if loss > best + 1e-12:
            best, pair = loss, [peak_day, day]
    return [round(100*(last/first-1),8) if first else None, round(100*best,8), pair]


def recompute(rows, query_id, query, hover_days=()):
    start, end = scope(query_id, query, rows)
    ds = sorted(day for day, r in rows.items() if "c" in r)
    days = [d for d in ds if start <= d <= end]
    if not days:
        return {"observation": [start,end], "usable": 0}
    anchor = adjustment_anchor(query,end)
    raw = [(d,rows[d]["c"]) for d in days]
    anchor_factor = rows.get(anchor,{}).get("f")
    mode = "raw"
    series = raw
    if anchor_factor and all(rows[d].get("f") for d in days) and ("前复权" in query or query_id == "kline_extra_K04"):
        adjusted = [(d,rows[d]["c"]*rows[d]["f"]/anchor_factor) for d in days]
        if "前复权" in query:
            series, mode = adjusted, "anchor_adjusted"
    else:
        adjusted = None
    timestamps = sorted(set([days[0],days[len(days)//2],days[-1]]))
    for i in range(1,len(days)):
        if rows[days[i]].get("f") != rows[days[i-1]].get("f"):
            timestamps.extend(days[max(0,i-1):i+2])
    checks = {}
    for d in dict.fromkeys((*timestamps,*(d for d in hover_days if d in rows))):
        item=rows[d].copy()
        if anchor_factor and item.get("f"):
            item.update({"adj_"+k: round(item[k]*item["f"]/anchor_factor,7) for k in ("o","h","l","c") if k in item})
        checks[d]=item
    result={"window":[start,end],"n":len(days),"actual":[days[0],days[-1]],
            "basis":mode,"anchor_factor":anchor_factor,"first_previous":ds[ds.index(days[0])-1] if ds.index(days[0]) else None,
            "samples":checks,"raw_stats_pct":summarize_stats(raw),"chosen_stats_pct":summarize_stats(series)}
    result["factor_transitions"]=market_factor_transitions(rows,days)
    if "隔夜跳空" in query and "前复权" in query and mode=="anchor_adjusted":
        opens={d:rows[d]["o"]*rows[d]["f"]/anchor_factor for d in days if "o" in rows[d]}
        closes=dict(series)
        pre=rows[days[0]].get("prev")
        prev_day=result["first_previous"]
        first_previous_adjusted=None
        if prev_day and rows[prev_day].get("f"):
            first_previous_adjusted=rows[prev_day]["c"]*rows[prev_day]["f"]/anchor_factor
        elif pre:
            first_previous_adjusted=pre*rows[days[0]]["f"]/anchor_factor
        prior_closes=[first_previous_adjusted]+[closes[d] for d in days[:-1]]
        gaps=[(d,round(100*(opens[d]/prior-1),8)) for d,prior in zip(days,prior_closes) if prior and d in opens]
        result["overnight_gap_pct"]={"verified_days":len(gaps),"first_day_comparable":bool(first_previous_adjusted),
            "largest_absolute":sorted(gaps,key=lambda x:abs(x[1]),reverse=True)[:3]}
        if all(opens.get(d) for d in days[1:]) and all(closes[d] for d in days):
            pairs=list(zip(days,days[1:]))
            overnight=math.prod(opens[d]/closes[prev] for prev,d in pairs)
            intraday=math.prod(closes[d]/opens[d] for d in days[1:])
            result["return_attribution_close_to_close_pct"]={"window":[days[0],days[-1]],
                "overnight_compounded":round(100*(overnight-1),8),"intraday_compounded":round(100*(intraday-1),8),
                "combined":round(100*(overnight*intraday-1),8),"first_overnight_included":False}
        quarters={}
        for d,c in series:
            quarter=f"{d[:4]}-Q{(int(d[5:7])-1)//3+1}"
            quarters.setdefault(quarter,[]).append((d,c))
        result["quarter_return_endpoints"]={}
        previous=None
        for quarter,seq in quarters.items():
            result["quarter_return_endpoints"][quarter]={"first":seq[0],"last":seq[-1],
                "prior_period_close":previous,"within_quarter_pct":summarize_stats(seq)[0],
                "chained_pct":round(100*(seq[-1][1]/previous[1]-1),8) if previous else None,
                "window_anchored_chain_pct":round(100*(seq[-1][1]/(previous or series[0])[1]-1),8)}
            previous=seq[-1]
    if adjusted and adjusted!=raw:
        result["adjusted_stats_pct"]=summarize_stats(adjusted)
    if all("h" in rows[d] and "l" in rows[d] for d in days):
        graph=[(d,rows[d]["h"],rows[d]["l"]) for d in days]
        if mode=="anchor_adjusted":
            graph=[(d,h*rows[d]["f"]/anchor_factor,l*rows[d]["f"]/anchor_factor) for d,h,l in graph]
        result["extremes_H_L"]=[max(graph,key=lambda a:a[1])[:2],(lambda a:(a[0],a[2]))(min(graph,key=lambda a:a[2]))]
    if re.search(r"绿涨红跌|红涨绿跌|红阳绿阴",query) and all("o" in rows[d] for d in days):
        result["candle_directions"]=[
            [d,"up" if rows[d]["c"]>rows[d]["o"] else "down" if rows[d]["c"]<rows[d]["o"] else "flat"]
            for d in days
        ]
    if all(term in query for term in ("假阳", "假阴", "阳线")):
        counts=dict(bullish=0, above_previous=0, false_bullish=0, false_bearish=0)
        comparable=0
        for d in days:
            i=ds.index(d)
            row=rows[d]
            previous=row.get("prev") or (rows[ds[i-1]]["c"] if i else None)
            if not previous or "o" not in row:
                continue
            o,c=row["o"],row["c"]
            comparable+=1
            counts["bullish"]+=c>o
            counts["above_previous"]+=c>previous
            counts["false_bullish"]+=c>o and c<previous
            counts["false_bearish"]+=c<o and c>previous
        if comparable==len(days):
            result["shape_counts"]={**counts,"false_total":counts["false_bullish"]+counts["false_bearish"],
                                    "days":comparable,"basis":"raw; provider previous close or preceding trading close"}
    if query_id=="kline_08":
        by_month={}
        for d,c in series:
            by_month.setdefault(d[:7],[]).append((d,c))
        result["months"]={ym:[len(seq),seq[0][0],seq[-1][0],*summarize_stats(seq)[:2]] for ym,seq in by_month.items()}
    if query_id in {"kline_extra_K01","kline_extra_K02","kline_extra_K06","kline_extra_K07","kline_extra_K08","kline_extra_K09","kline_extra_K10"}:
        mas={}
        for d in sorted(set(timestamps) | {day for day in hover_days if day in days}):
            index=ds.index(d)
            enriched={}
            for length in (5,20):
                prior=ds[index-length+1:index+1]
                if len(prior)==length and (mode=="raw" or all(rows[x].get("f") for x in prior)):
                    samples=[rows[x]["c"]*(rows[x]["f"]/anchor_factor if mode=="anchor_adjusted" else 1) for x in prior]
                    avg=statistics.mean(samples)
                    enriched[f"MA{length}"]=round(avg,8)
                    if length==20:
                        enriched["single_minus_full"]=round(samples[-1]-avg,8)
                        enriched["close_bias_pct"]=round(100*(samples[-1]/avg-1),8) if avg else None
            mas[d]=enriched
        index=ds.index(days[0])
        result["warmup_rows"]=index
        result["MA_using_source_days_before_cleaning"]=mas
        first_window=ds[max(0,index-19):index+1]
        if days[0] in mas and "MA20" in mas[days[0]]:
            result["first_MA20_window"]={"basis":mode,"closes":[[d,round(rows[d]["c"]*(
                rows[d]["f"]/anchor_factor if mode=="anchor_adjusted" else 1),8)] for d in first_window]}
    if query_id in {"kline_extra_K05","kline_extra_K07"}:
        pool=[(d,rows[d]["c"]*(rows[d]["f"]/anchor_factor if mode=="anchor_adjusted" else 1))
              for d in ds if mode=="raw" or rows[d].get("f")]
        rs=[(d,c/prior-1) for ((_,prior),(d,c)) in zip(pool,pool[1:]) if start<=d<=end and prior]
        if len(rs)>1:
            mu=statistics.mean(r for _,r in rs); sigma=statistics.stdev(r for _,r in rs)
            result["sample_return_stats"]={"n":len(rs),"mean":mu,"stdev_ddof1":sigma,"annual250":sigma*250**0.5,
                                           "outliers_2sd":[d for d,r in rs if abs(r-mu)>2*sigma]}
    if query_id=="kline_extra_K08" and result["first_previous"]:
        prior = rows[result["first_previous"]]
        directions = []
        for day in days:
            current = rows[day]
            prev = current.get("prev")
            if prev is None and prior.get("f") and prior["f"] == current.get("f"):
                prev = prior["c"]
            if not prev or "v" not in prior or "v" not in current:
                break
            directions.append((current["c"]>prev,current["v"]>prior["v"]))
            prior = current
        if len(directions)==len(days):
            indices = [i for i,flags in enumerate(directions[:-1]) if all(flags)]
            result["quadrants"] = {
                "counts":{label:directions.count(flags) for label,flags in
                          [("价涨量增",(True,True)),("价涨量不增",(True,False)),
                           ("价不涨量增",(False,True)),("价不涨量不增",(False,False))]},
                "observable":[days[i] for i in indices],
                "next_up":[days[i+1] for i in indices if directions[i+1][0]]}
    if query_id=="kline_extra_K09" and raw[-1][1]>0:
        price = Decimal(str(raw[-1][1]))
        assets = 100*price + 20000
        target = assets*Decimal("0.40")
        theoretical = (target-100*price)/price
        lots = min(max(int(theoretical/100),-1),int(20000/(100*price)))
        result["rebalance"] = dict(assets=float(assets),target=float(target),trade_shares=lots*100,
            theoretical_shares=float(theoretical),before_pct=float(10000*price/assets),
            after_pct=float(10000*(1+lots)*price/assets))
    if query_id=="kline_extra_K03" and all("a" in rows[d] and "v" in rows[d] for d in days):
        v=sum(rows[d]["v"] for d in days)
        if v:
            vwap=sum(rows[d]["a"] for d in days)/v
            result["vwap_if_source_units_yuan_and_shares"]=[vwap,raw[-1][1],vwap-raw[-1][1],100*(vwap/raw[-1][1]-1)]
    return result


def delivery_samples(workspace, declared):
    result={}
    for name in declared:
        try:
            f=inside(workspace,name)
            if not f.is_file() or f.suffix.lower() not in {".csv",".md",".json"}:
                continue
            if f.suffix.lower()==".csv":
                with f.open(encoding="utf-8-sig",errors="replace") as stream:
                    rows=list(csv.reader(stream))
                points=sorted({0,1,2,len(rows)//2,len(rows)-1})
                has_header=bool(rows and any(re.fullmatch(r"date|日期|交易日期|trade_date|datetime|time",cell.strip(),re.I) for cell in rows[0]))
                result[name]={"physical_rows":len(rows),"header_rows":int(has_header),
                              "data_rows":len(rows)-int(has_header),
                              "sample_rows":[rows[i][:22] for i in points if 0<=i<len(rows)]}
            elif f.suffix.lower()==".json":
                j=read(f)
                if isinstance(j,list):
                    result[name]={"entries":len(j),"entry_fields":list(j[0].keys()) if j and isinstance(j[0],dict) else []}
                elif isinstance(j,dict):
                    result[name]={"root_keys":list(j.keys())[:25],"rows_per_table":[len(t.get("time",[]))
                                  for t in j.get("tables",[]) if isinstance(t,dict)]}
            else:
                text=f.read_text("utf-8-sig",errors="replace")
                excerpts=[line.strip()[:260] for line in text[1200:].splitlines()
                    if re.search(r"整段|全区间|单月|季度|隔夜|复权因子|跳空|极值|最高|最低|预热|去重|取数时间|数据来源|公司行动",line)]
                result[name]={"start":text[:1200],"focused_excerpts":excerpts[:12]}
        except (OSError,ValueError,csv.Error):
            continue
    return result


def delivery_brush_windows(workspace, declared, windows, query):
    """Independently recompute the delivered CSV totals, without treating the CSV as market truth."""
    checks=[]
    adjusted="前复权" in query
    price_names=(r"(?:{key}_(?:adj|adjusted)|(?:adj|adjusted)_{key}|前复权[_ ]*{zh}(?:价)?|{zh}(?:价)?[_（( ]*前复权[）)]*)"
                 if adjusted else r"(?:{key}(?:_raw)?|raw_{key}|{zh}(?:价)?)")
    for name in declared:
        if not name.lower().endswith(".csv"):
            continue
        try:
            with inside(workspace,name).open(encoding="utf-8-sig",newline="") as stream:
                records=csv.DictReader(stream)
                fields={x.strip().lower():x for x in (records.fieldnames or [])}
                def column(pattern):
                    return next((key for label,key in fields.items() if re.fullmatch(pattern,label)),None)
                day=column(r"date|日期|交易日期")
                high=column(price_names.format(key="high",zh="最高"))
                low=column(price_names.format(key="low",zh="最低"))
                volume=column(r"volume(?:_shares)?|vol|成交量(?:[_ (（]*股[）)]*)?")
                if not all((day,high,low,volume)):
                    continue
                rows=[(r[day].strip(),r) for r in records if r.get(day) and re.fullmatch(DATE,r[day].strip())]
                rows.sort(key=lambda entry:entry[0])
                for start,end in windows:
                    chosen=[(d,r) for d,r in rows if start<=d<=end]
                    dates=[d for d,_ in chosen]
                    if not dates or dates[0]!=start or dates[-1]!=end or len(dates)!=len(set(dates)):
                        continue
                    fields_in_window=[[Decimal((r.get(key) or "").replace(",","")) for key in (high,low,volume)] for _,r in chosen]
                    if any(not all(v.is_finite() for v in row) or row[0]<row[1] or row[2]<0 for row in fields_in_window):
                        continue
                    highs,lows,volumes=zip(*fields_in_window)
                    checks.append({"file":name,"range":[start,end],"days":len(dates),
                        "volume_shares":str(sum(volumes)),"max_volume_day":dates[volumes.index(max(volumes))],
                        "peak":[str(max(highs)),str(min(lows))]})
        except (OSError,UnicodeError,ValueError,TypeError,InvalidOperation,csv.Error):
            continue
    return checks


def compare_delivered_adjustment(workspace, declared, market, query):
    if "前复权" not in query:
        return []
    checks=[]
    for name in declared:
        if not name.lower().endswith(".csv"):
            continue
        try:
            with inside(workspace,name).open(encoding="utf-8-sig") as stream:
                table=csv.DictReader(stream)
                fields=table.fieldnames or []
                day=next((k for k in fields if k.strip().lower() in {"date","日期","交易日期"}),None)
                adj=next((k for k in fields if re.fullmatch(r"(?:收盘(?:价)?[_ （(]*前复权[）)]*|前复权[_ ]*收盘(?:价)?|(?:adj|adjusted)_close|close_(?:adj|adjusted))",k,re.I)),None)
                if not day or not adj:
                    continue
                rows={r[day]:r[adj] for r in table if r.get(day) and r.get(adj)}
        except (OSError, UnicodeError, csv.Error):
            continue
        adjusted=[(symbol,v) for symbol,v in market["recomputations"].items() if v.get("basis")=="anchor_adjusted"]
        for symbol, reference in adjusted if len(adjusted)==1 else ():
            samples=sorted(reference["samples"].items())
            for index,(d,source) in enumerate(samples):
                anchor=reference["anchor_factor"]
                if d not in rows or not source.get("f") or not source.get("adj_c"):
                    continue
                try:
                    displayed=Decimal(rows[d])
                    if not displayed.is_finite():
                        continue
                    expected=Decimal(str(source["adj_c"]))
                    tolerance=max(Decimal('0.000001'),Decimal(1).scaleb(displayed.as_tuple().exponent)/2)
                    inverse=Decimal(str(source["c"]*anchor/source["f"]))
                except (InvalidOperation, ValueError, OverflowError):
                    continue
                if abs(displayed-expected)<=tolerance:
                    continue
                base={"file":name,"symbol":symbol,"field":adj,"date":d,"delivered":str(displayed),
                        "source_raw":source["c"],"factor_today":source["f"],"factor_anchor":anchor,"expected":str(expected)}
                if abs(displayed-inverse)<=tolerance:
                    checks.append({**base,"kind":"inverse","inverse":str(inverse)})
                elif 0<index<len(samples)-1:
                    prior_date,prior=samples[index-1]
                    next_date,following=samples[index+1]
                    if not all(x.get("f") and x.get("adj_c") for x in (prior,following)):
                        continue
                    old_factor=Decimal(str(source["c"]*prior["f"]/anchor))
                    try:
                        nearby_dates_all_match=all(abs(Decimal(rows[date])-Decimal(str(row["adj_c"])))<=tolerance
                            for date,row in ((prior_date,prior),(next_date,following)))
                    except (KeyError,InvalidOperation):
                        continue
                    if (source["f"]!=prior["f"] and source["f"]==following["f"]
                            and abs(displayed-old_factor)<=tolerance and nearby_dates_all_match):
                        checks.append({**base,"kind":"stale_boundary_factor","old_factor":prior["f"],
                            "old_factor_price":str(old_factor),"matched_adjacent_dates":[prior_date,next_date]})
    return checks[:8]


def frames(page):
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def probe_folded_tables(page):
    records=[]
    for detail in page.locator("details:not([open]):has(table) > summary:visible").element_handles()[:3]:
        title=detail.inner_text()[:100]
        detail.click(timeout=1500)
        frames(page)
        data=detail.evaluate(r"""s => [...s.parentElement.querySelectorAll('table')].map(t=>{
          const rows=[...t.rows].filter(r=>r.getClientRects().length);
          const dates=rows.map(r=>r.cells[0]?.innerText.trim().match(/^20\d\d-\d\d-\d\d(?!\d)/)?.[0]).filter(Boolean);
          return {header:rows[0]?.innerText.slice(0,250),table_rows_including_headers:rows.length,rows:dates.length,distinct_dates:new Set(dates).size,
            first:dates[0],last:dates.at(-1),sample:rows[1]?.innerText.slice(0,220)};
        })""")
        detail.click(timeout=1500)
        records.append({"summary":title,"tables":data})
    return records


def probe_canvas_markers(page, plot, coordinates):
    events=[]
    for label,(x,y) in coordinates:
        if not (0<x<1 and 0<y<1):
            continue
        box=plot.bounding_box()
        page.mouse.click(box["x"]+box["width"]*x,box["y"]+box["height"]*y)
        frames(page)
        result=page.evaluate(r"""() => {
          const title=[...document.querySelectorAll('h2,h3,h4,[role=heading]')].find(h=>
            h.getClientRects().length && /跳空.*20\d\d-\d\d-\d\d/.test(h.innerText));
          if(!title)return null;
          let p=title.parentElement;
          while(p && !p.querySelector('table'))p=p.parentElement;
          const t=p?.querySelector('table');
          if(!p||!t||p===document.body)return null;
          return {title:title.innerText, dates:[...t.rows].map(r=>r.cells[0]?.innerText.trim().match(/^20\d\d-\d\d-\d\d/)?.[0]).filter(Boolean),
            summary:p.querySelector('p')?.innerText.slice(0,250)};
        }""")
        if result:
            events.append({"marker":label,"position":[round(x,4),round(y,4)],**result})
            page.keyboard.press("Escape")
            if page.get_by_role("button",name="×",exact=True).filter(visible=True).count():
                page.get_by_role("button",name="×",exact=True).filter(visible=True).first.click(timeout=1200)
    return events


EVENT_CONTROLS=r"""() => {
  const out=[];
  const used=new Set();
  for(const x of document.querySelectorAll('button,[role="button"],summary,a,[onclick],div,span')){
    const text=x.innerText?.trim()||'';
    if(text.length>135 || !x.getClientRects().length)continue;
    const dates=text.match(/20\d\d-\d\d-\d\d/g) || [];
    if(dates.length!==1 || !/跳空|[①②③]|[+−-]\d|%|排名/.test(text))continue;
    if(!x.matches('button,[role="button"],summary,a,[onclick]') && getComputedStyle(x).cursor!=='pointer')continue;
    if(used.has(dates[0]))continue;
    used.add(dates[0]);
    x.setAttribute('data-kline-event-probe',String(out.length));
    out.push([dates[0],text]);
    if(out.length===6)break;
  }
  return out;
}"""

EVENT_TABLES=r"""() => [...document.querySelectorAll('table')].filter(t=>t.getClientRects().length).map(t=>({
  label:t.closest('[role="dialog"],section,article')?.querySelector('h2,h3,h4')?.innerText.slice(0,120),
  dates:[...t.rows].filter(r=>r.getClientRects().length).map(r=>r.cells[0]?.innerText.trim().match(/^20\d\d-\d\d-\d\d/)?.[0]).filter(Boolean)
})).filter(x=>x.dates.length>=3 && x.dates.length<=15)"""


def probe_event_controls(page):
    events=[]
    targets=page.evaluate(EVENT_CONTROLS)
    for index,(day,label) in enumerate(targets):
        if index:
            page.reload(wait_until="load",timeout=10000)
            frames(page)
            page.evaluate(EVENT_CONTROLS)
        before=page.evaluate(EVENT_TABLES)
        try:
            if len(targets)>1 and any(day in table["dates"] for table in before):
                other=1 if index==0 else 0
                page.locator(f'[data-kline-event-probe="{other}"]').click(timeout=1600)
                frames(page)
                before=page.evaluate(EVENT_TABLES)
            page.locator(f'[data-kline-event-probe="{index}"]').click(timeout=1600)
        except Exception:
            continue
        frames(page)
        after=page.evaluate(EVENT_TABLES)
        match=next((r for r in after if day in r["dates"] and r not in before),None)
        if match:
            events.append({"marker":label,"title":day,"dates":match["dates"],"summary":match.get("label")})
    if targets:
        page.reload(wait_until="load",timeout=10000)
        frames(page)
    return events


def drag(page, box, start, end, height=.35):
    y=box["y"]+box["height"]*height
    page.mouse.move(box["x"]+box["width"]*start,y)
    page.mouse.down()
    try:
        page.mouse.move(box["x"]+box["width"]*end,y,steps=10)
    finally:
        page.mouse.up()
    frames(page)


def probe_brush(page, plot):
    toggle=page.get_by_role("button",name=re.compile(r"^(?:开启)?(?:框选(?:统计|模式|区间)?|区间框选|模式\s*[:：]\s*平移)$")).filter(visible=True)
    shift_hint=bool(page.get_by_text(re.compile(r"Shift\s*[+＋]?\s*(?:键\s*)?(?:拖拽|拖动|drag)",re.I)).filter(visible=True).count())
    if not toggle.count() and not shift_hint:
        return []
    mode="toggle"
    if toggle.count():
        toggle.first.click(timeout=1500)
    else:
        mode="shift_drag"
    plot.scroll_into_view_if_needed()
    box=plot.bounding_box()
    if not box:
        return []
    states=[]
    for start,end in ((.28,.44),(.56,.84)):
        page.evaluate("""() => { window.__klineBeforeBrush=new WeakMap(
          [...document.querySelectorAll('section,article,div,p,span')].filter(x=>x.getClientRects().length)
            .map(x=>[x,x.innerText.trim()])); }""")
        if mode=="shift_drag":
            page.keyboard.down("Shift")
        try:
            drag(page,box,start,end)
        finally:
            if mode=="shift_drag":
                page.keyboard.up("Shift")
        capture=page.evaluate(r"""() => {
          const range=/20\d\d-\d\d-\d\d\s*(?:收盘\s*)?[~～至—→]\s*20\d\d-\d\d-\d\d/;
          const captions=[/总成交(?:量|股数)|选区总量|累计成交量/,/最大(?:单日)?(?:成交)?量|成交量峰值/,/最高(?:价|点)?/,/最低(?:价|点)?/];
          const changed=[...document.querySelectorAll('section,article,div,p,span')].filter(x=>x.getClientRects().length)
            .map(x=>x.innerText.trim()===window.__klineBeforeBrush?.get(x)?'':x.innerText.trim())
            .filter(x=>x && x.length<1800);
          const summaries=changed.filter(x=>captions.filter(r=>r.test(x)).length>=3 && /\d/.test(x));
          const dateRanges=changed.filter(x=>x.length<160 && range.test(x) && !/回撤|峰值|谷值/.test(x));
          dateRanges.sort((a,b)=>Number(/框选|选中|选区|交易日/.test(b))-Number(/框选|选中|选区|交易日/.test(a))||a.length-b.length);
          summaries.sort((a,b)=>a.length-b.length);
          return {summary:summaries[0],range:dateRanges[0]};
        }""")
        summary=capture.get("summary")
        if summary:
            range_text=capture.get("range","")
            summary_window=selected_window(summary)
            window=summary_window or selected_window("选区\n"+range_text)
            if summary_window:
                start_day,end_day=summary_window
                selected=re.search(rf"{start_day}\s*[~～至—→]\s*{end_day}",summary)
                if selected:
                    summary=summary[selected.start():]
                range_text=""
            states.append({"mode":mode,"drag_fractions":[start,end],"selected_dates":window,
                           "displayed":("\n".join(s for s in (range_text,summary) if s))[:1000]})
    return states


def selected_window(text):
    close_range=re.search(rf"({DATE})\s*收盘\s*[~～至—→]\s*({DATE})\s*收盘",text)
    if close_range:
        return close_range.groups()
    for i,line in enumerate(lines:=text.splitlines()):
        match=re.search(rf"({DATE})\s*[~～至—→]\s*({DATE})",line)
        if not match:
            continue
        preceding=lines[i-1] if i else ""
        if "回撤" in preceding or "峰" in line or "谷" in line:
            continue
        if re.search(r"区间|选区|交易日",line+preceding) or (i+1<len(lines) and "交易日" in lines[i+1]):
            return match.groups()
    return None


def hover_reading(page, plot):
    dom=page.evaluate(HOVER)
    if dom:
        return ([[re.sub(r"(20\d{2})年(\d{1,2})月(\d{1,2})日",
                         lambda m:f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}",text),clip]
                 for text,clip in dom],"dom")
    return plot.evaluate(CANVAS_HOVER),"canvas_text"


def probe_hover_dates(page, plot, box, fractions=(.12,.88)):
    dates=[]
    for fraction in fractions:
        page.mouse.move(box["x"]+box["width"]*fraction,box["y"]+box["height"]*.38)
        frames(page)
        tips,_=hover_reading(page,plot)
        dates.append(next((m[0] for text,_ in tips for m in re.finditer(DATE,text)),None))
    return dates


def hover_samples(page, plot, box):
    quotes,sources=[],[]
    for position in (.12,.50,.88):
        page.mouse.move(box["x"]+box["width"]*position,box["y"]+min(110,box["height"]*.30))
        frames(page)
        found,source=hover_reading(page,plot)
        if found:
            quotes.append([position,found[:2]])
            sources.append([position,source])
    return quotes,sources


def chart_window(page, plot):
    plot.scroll_into_view_if_needed(timeout=1700)
    box=plot.bounding_box()
    if not box:
        return {"edge_dates":[],"axis_dates":[]}
    return {"edge_dates":probe_hover_dates(page,plot,box),"axis_dates":plot.evaluate(PLOT_STATE)["axis_dates"]}


def observed_window_edges(window, baseline):
    after,before=window["edge_dates"],baseline["edge_dates"]
    if len(after)==2 and len(before)==2 and all(after+before):
        return [date.fromisoformat(d).toordinal() for d in after],[date.fromisoformat(d).toordinal() for d in before],False
    intervals=[]
    for sample in (window,baseline):
        values=sample.get("axis_dates",[])
        if len(values)<4 or not all(re.fullmatch(r"\d{2}-\d{2}",d) for d in values):
            return [],[],False
        try:
            ticks=list(dict.fromkeys(date.fromisoformat("2000-"+d).toordinal() for d in values))
        except ValueError:
            return [],[],False
        if len(ticks)<4 or ticks!=sorted(ticks):
            return [],[],False
        intervals.append([ticks[0],ticks[-1]])
    return *intervals,True


def zoomed(window, baseline):
    after,before,approximate=observed_window_edges(window,baseline)
    if not after or not (before[0]<=after[0]<=after[1]<=before[1] and after!=before):
        return False
    return not approximate or (before[1]-before[0])-(after[1]-after[0])>=3


def translated(window, baseline):
    after,before,approximate=observed_window_edges(window,baseline)
    if not after or not ((after[0]>before[0] and after[1]>before[1]) or (after[0]<before[0] and after[1]<before[1])):
        return False
    return not approximate or abs((after[1]-after[0])-(before[1]-before[0]))<=4


def probe_zoom_controls(page, plot, baseline):
    pattern=r"^(?:[+＋]|放大(?:\s*[+＋])?|Zoom\s*(?:In|[+＋]))$"
    button=page.get_by_role("button",name=re.compile(pattern,re.I)).filter(visible=True).first
    if not button.count():
        return {}
    label=button.inner_text() or button.get_attribute("aria-label")
    button.click(timeout=1500)
    frames(page)
    current=chart_window(page,plot)
    result={"zoom_control":label,"before":baseline,"after":current,"zoom_observed":zoomed(current,baseline)}
    reset_pattern=r"^(?:重置(?:缩放|视图)?|复位|Reset(?: View)?)$"
    reset=page.get_by_role("button",name=re.compile(reset_pattern,re.I)).filter(visible=True).first
    if not reset.count():
        reset=page.get_by_role("button",name=re.compile(r"^(?:全区间|全量|全部|全段|整段)$")).filter(visible=True).first
    if reset.count():
        result["reset_control"]=reset.inner_text() or reset.get_attribute("aria-label")
        reset.click(timeout=1500)
        frames(page)
        restored=chart_window(page,plot)
        result["restored"]=restored
        result["restore_observed"]=bool(result["zoom_observed"] and restored["edge_dates"]==baseline["edge_dates"])
    return result


def range_readout(page):
    return page.locator("input[type=range]:visible").evaluate_all(r"""nodes=>nodes.flatMap(el=>{
      for(let p=el.parentElement,depth=0;p&&depth<3;p=p.parentElement,depth++){
        const text=p.innerText||'';
        if(text.length>140||p.querySelectorAll('input[type=range]').length!==1)break;
        const days=text.match(/20\d{2}-\d{2}-\d{2}/g);
        if(days?.length===2)return [{control:el.id||el.name||'range',value:el.value,dates:days}];
      }
      return [];
    })""")


def probe_pan(page, plot, narrowed, initial, height=.35):
    if not zoomed(narrowed,initial):
        return {}
    box=plot.bounding_box()
    if not box:
        return {}
    last=None
    for start,end in ((.55,.28),(.45,.72)):
        nav_before=range_readout(page)
        drag(page,box,start,end,height)
        after=chart_window(page,plot)
        nav_after=range_readout(page)
        last={"before":narrowed,"after":after,"drag_fractions":[start,end],
              "translation_observed":translated(after,narrowed),
              "navigation_before":nav_before,"navigation_after":nav_after}
        if last["translation_observed"]:
            break
        narrowed=after
        box=plot.bounding_box()
    return last


def probe_crosshair(page,plot):
    plot.scroll_into_view_if_needed(timeout=1800)
    box=plot.bounding_box()
    if not box:
        return {}
    cases=[]
    for fraction in (.27,.65):
        page.mouse.move(box["x"]+fraction*box["width"],box["y"]+min(105,box["height"]*.25))
        frames(page)
        lines=plot.evaluate(r"""(main,x)=>{
          const base=main.getBoundingClientRect();
          const candidates=[];
          for(const canvas of document.querySelectorAll('canvas')){
            const r=canvas.getBoundingClientRect();
            if(!r.width||r.height<55||Math.abs(r.left-base.left)>16||Math.abs(r.width-base.width)>base.width*.12)continue;
            const match=(window.__klineCrosshairGuides?.get(canvas)||[])
              .find(([frac])=>Math.abs(r.left+r.width*frac-x)<base.width*.045);
            if(match)candidates.push({panel:canvas.id||String([...document.querySelectorAll('canvas')].indexOf(canvas)),
                                      primary:canvas===main,x:Math.round(r.left+r.width*match[0]),
                                      long:match[1]<.25&&match[2]>.75});
          }
          return candidates;
        }""",box["x"]+fraction*box["width"])
        groups={v["panel"]:v for v in lines}
        primary=next((v for v in lines if v["primary"]),None)
        if not primary:
            return {}
        cases.append({"primary":primary,"panels":groups})
    first,second=cases
    p1,p2=first["primary"],second["primary"]
    if abs(p2["x"]-p1["x"])<box["width"]*.2:
        return {}
    common=set(first["panels"])&set(second["panels"])-{p1["panel"]}
    aligned=any(all(abs(case["panels"][panel]["x"]-case["primary"]["x"])<=2 for case in cases) for panel in common)
    shared=p1["long"] and p2["long"] and page.locator("canvas:visible").evaluate_all(
        "nodes=>nodes.filter(n=>n.getBoundingClientRect().height>=120).length") == 1
    return {"samples":cases,"separate_panels_aligned":aligned,"shared_canvas_full_height":shared}


def probe_slider(page, plot, narrowed, wheel_narrowed, linked=False):
    native=page.locator('input[type="range"]:visible,[role="slider"]:visible')
    navigator=page.locator('canvas:visible')
    candidates=[(handle,"native_range") for handle in native.element_handles()[:3]]
    for canvas in navigator.element_handles():
        if canvas.evaluate(r"""c=>/slider|navigator|minimap|\bmini\b|\bnav(?:cv|canvas)?\b|sl(?:d|dr)(?:cv|canvas)?\b|滑块|滑条|缩放条|范围控制/i.test(
            [c.id,c.className,c.getAttribute('aria-label'),c.parentElement?.id,c.parentElement?.className].join(' '))"""):
            candidates.append((canvas,"navigator_canvas"))
    def volume_panel_dates(handle):
        for panel in navigator.element_handles():
            if panel.evaluate("(node,control)=>node===control",handle) or panel.evaluate("(node,plot)=>node===plot",plot.element_handle()):
                continue
            box=panel.bounding_box()
            if not box or box["width"]<200 or box["height"]<60:
                continue
            panel.scroll_into_view_if_needed(timeout=1800)
            dates=probe_hover_dates(page,panel,panel.bounding_box())
            if dates and all(dates):
                return dates
        return []

    for handle,kind in candidates:
        if kind=="navigator_canvas" and not wheel_narrowed:
            continue
        handle.scroll_into_view_if_needed(timeout=1800)
        box=handle.bounding_box()
        if not box or box["width"]<35 or box["height"]<4:
            continue
        values=handle.evaluate(r"""x=>({label:x.getAttribute('aria-label')||x.id||x.title||x.tagName,
          value:x.value??x.getAttribute('aria-valuenow'),min:x.min??x.getAttribute('aria-valuemin'),max:x.max??x.getAttribute('aria-valuemax')})""")
        fraction=.50
        if kind=="native_range" and all(values[k] not in (None,"") for k in ("value","min","max")):
            low,high=float(values["min"]),float(values["max"])
            if high>low:
                raw=(float(values["value"])-low)/(high-low)
                inset=min(8,box["width"]*.10)/box["width"]
                fraction=inset+(1-2*inset)*raw
        ends=(.70,.30) if kind=="navigator_canvas" else (fraction+(.20 if fraction<.52 else -.20),)
        for end in ends:
            panel_before=volume_panel_dates(handle)
            handle.scroll_into_view_if_needed(timeout=1800)
            box=handle.bounding_box()
            if not box:
                break
            drag(page,box,fraction,end,.50)
            value_after=handle.evaluate("x=>x.value??x.getAttribute('aria-valuenow')")
            current=chart_window(page,plot)
            before_dates,after_dates=narrowed["edge_dates"],current["edge_dates"]
            axis_proof=translated(current,narrowed) or zoomed(current,narrowed) or zoomed(narrowed,current)
            if axis_proof or (before_dates and after_dates and all(before_dates+after_dates) and before_dates!=after_dates):
                panel_after=volume_panel_dates(handle) if panel_before else []
                shared=probe_crosshair(page,plot) if linked and not panel_before else {}
                synchronized=(panel_before==before_dates and panel_after==after_dates
                              if panel_before and panel_after else None)
                return {"kind":kind,"control":values["label"],"before":narrowed,"after":current,
                        "value_before":values["value"],"value_after":value_after,"drag_fractions":[fraction,end],
                        "date_change_observed":True,"source":"hover_dates" if all(before_dates+after_dates) else "axis_dates",
                        "secondary_dates":{"before":panel_before,"after":panel_after},
                        "panels_synchronized":synchronized,
                        "shared_canvas_after_drag":bool(shared.get("shared_canvas_full_height"))}
            narrowed=current
        if kind=="native_range":
            for key in ("Home","End"):
                old=chart_window(page,plot)
                old_value=handle.evaluate("el=>el.value??el.getAttribute('aria-valuenow')")
                handle.press(key,timeout=1500)
                frames(page)
                new_value=handle.evaluate("el=>el.value??el.getAttribute('aria-valuenow')")
                current=chart_window(page,plot)
                if new_value!=old_value and (translated(current,old) or zoomed(current,old) or zoomed(old,current)):
                    shared=probe_crosshair(page,plot) if linked else {}
                    return {"kind":kind,"control":values["label"],"before":old,"after":current,
                            "value_before":old_value,"value_after":new_value,"keyboard":key,
                            "date_change_observed":True,"source":"date_window_after_real_slider_key",
                            "shared_canvas_after_drag":bool(shared.get("shared_canvas_full_height"))}
    return {}


def probe_quote_exports(page,controls,press):
    quote_modes=[label for label in controls if re.fullmatch(QUOTE_MODES,label)]
    results=[]
    for mode in quote_modes:
        if not press(mode):
            continue
        frames(page)
        stats=page.evaluate(STATE)
        control=page.get_by_text(re.compile(r"(?:导出|下载).{0,18}(?:明细|CSV|行情|数据)",re.I)).filter(visible=True).first
        if not control.count():
            continue
        try:
            with page.expect_download(timeout=2000) as event:
                control.click(timeout=1600)
            download=event.value
            path=download.path()
            if path.stat().st_size>2_000_000:
                continue
            content=path.read_text(encoding="utf-8-sig")
            rows=list(csv.reader(content.splitlines()))
            if len(rows)<2 or not any(re.search(r"date|日期|交易日",column,re.I) for column in rows[0]):
                continue
            indices=sorted({1,2,min(3,len(rows)-1),len(rows)//2,len(rows)-1})
            results.append({"mode":mode,"headers":rows[0][:24],"data_rows":len(rows)-1,
                "display_summary":stats["header"][:1050],"display_plot_hashes":stats["hashes"],
                "malformed_rows":sum(len(row)!=len(rows[0]) for row in rows[1:]),"sample_rows":[rows[i][:24] for i in indices if i<len(rows)],
                "sha256":hashlib.sha256(content.encode()).hexdigest()})
            download.delete()
        except (PlaywrightError,OSError,UnicodeError,csv.Error):
            continue
    return results


def probe_quote_lookup(page, exports):
    inputs = page.locator("input[type=date]:visible")
    if not inputs.count():
        inputs = page.locator("input[id*=lookup i]:visible, input[id*=diffDate i]:visible, input[id*=queryDate i]:visible")
    controls=[(control,None) for control in inputs.all()[:2]]
    if not controls:
        for select in page.locator("select:visible").all():
            dates=select.locator("option").evaluate_all("xs=>xs.map(x=>x.value)")
            if len(dates)>=2 and all(re.fullmatch(DATE,day) for day in dates):
                controls.append((select,dates))
                break
    seen=set()
    records=[]
    for control,options in controls:
        chosen=[]
        for export in exports:
            for row in export["sample_rows"][:4]:
                if row and re.fullmatch(DATE,row[0]) and row[0] not in seen:
                    chosen.append(row[0])
        chosen=list(dict.fromkeys(chosen))
        if options:
            chosen=[day for day in chosen if day in options] or [options[0],options[len(options)//2]]
        for day in chosen[:3]:
            page.evaluate("""() => {
                const read=()=>[...document.querySelectorAll('span, div, section, output, p, table')].filter(
                    el=>el.getClientRects().length&&el.innerText.length<=900);
                window.__qcLookupBefore=new WeakMap(read().map(el=>[el,el.innerText]));
            }""")
            try:
                if options:
                    control.select_option(day,timeout=1600)
                else:
                    control.fill(day,timeout=1600)
                    control.dispatch_event("change",timeout=1400)
                section=control.locator("xpath=ancestor::*[self::section or self::form or self::div][1]")
                press=section.get_by_role("button",name=re.compile(r"^查询(?:差值)?$")).first
                if not press.count():
                    press=page.get_by_role("button",name=re.compile(r"^查询(?:差值)?$")).filter(visible=True).first
                if press.count():
                    press.click(timeout=1600)
                frames(page)
                proof=page.evaluate(r"""() => {
                    const prev=window.__qcLookupBefore;
                    return [...document.querySelectorAll('span,div,section,output,p,table')].filter(el=>{
                        const t=el.innerText||'';
                        return el.getClientRects().length&&t.length<900&&t!==prev?.get(el)
                          &&/差值/.test(t)&&/原始/.test(t)&&/前复权/.test(t)&&/[+−-]?\d+\.\d+/.test(t);
                    }).map(el=>(el.innerText||'').replace(/\s+/g,' ').trim())
                      .sort((a,b)=>a.length-b.length).slice(0,3);
                }""")
                if proof:
                    records.append({"requested_date":day,"observed":proof})
                    seen.add(day)
            except PlaywrightError:
                continue
    return records


def cold_canvas_resize(page,plot):
    """Check a suspicious uninitialized Canvas before user interactions."""
    config=plot.evaluate(r"""el=>{
      const r=el.getBoundingClientRect();
      return {buffer:[el.width,el.height],css:[Math.round(r.width),Math.round(r.height)]};
    }""")
    if config["buffer"]!=[300,150] or config["css"][0]<600 or config["css"][1]<300:
        return None
    chromatic=r"""el=>{
      const data=el.getContext('2d').getImageData(0,0,el.width,el.height).data;
      let points=0;
      for(let i=0;i<data.length;i+=4){
        if(data[i+3]>50&&Math.max(data[i],data[i+1],data[i+2])-Math.min(data[i],data[i+1],data[i+2])>38)points++;
      }
      return points;
    }"""
    visible_labels=r"""el=>(window.__klineDrawText?.get(el)||[]).filter(([t,x,y])=>
        x>=0&&x<=el.width&&y>=0&&y<=el.height&&/^(?:\d{2,4}[-/])?\d{1,2}[-/]\d{1,2}$/.test(t))
        .map(([label])=>label)"""
    initial_pixels=plot.evaluate(chromatic)
    if initial_pixels>500 or plot.evaluate(visible_labels):
        return None
    view=page.viewport_size
    try:
        page.set_viewport_size({"width":view["width"]+3,"height":view["height"]})
        frames(page)
        after=plot.evaluate(chromatic)
        labels=plot.evaluate(visible_labels)
        if after>max(5000,30*initial_pixels) and len(labels)>=2:
            return {**config,"initial_chromatic_pixels":initial_pixels,"initial_axis_dates":[],
                    "after_resize_chromatic_pixels":after,"after_resize_axis_dates":labels}
        return None
    finally:
        page.set_viewport_size(view)
        page.reload(wait_until="load",timeout=10000)
        frames(page)


def browser_observation(context, f, run_id, screens, query=""):
    page=context.new_page()
    errors=[]; blocked=[]
    out={}
    page.on("pageerror",lambda err: errors.append(str(err)[:130]))
    page.on("requestfailed",lambda req: blocked.append(req.url[:160]))
    try:
        page.goto(f.as_uri(),wait_until="load",timeout=10000)
        frames(page)
        base=page.evaluate(STATE)
        controls=page.locator("button,select,input[type=range],[role=button]").evaluate_all(
            "(xs) => xs.filter(x=>x.getClientRects().length).slice(0,30).map(x=>[x.tagName,(x.innerText||x.title||'').trim().slice(0,50)])")
        provenance=page.locator("body").evaluate(r"""body=>body.innerText.split('\n')
          .map(s=>s.trim()).filter(s=>/取数时间|获取时间|抓取时间|行情来源|数据来源|公司行动依据|数据字段/.test(s))
          .slice(0,10).map(s=>s.slice(0,420))""")
        out={"initial":base,"controls":controls}
        if provenance:
            out["provenance_lines"]=provenance
        if re.search(PRICE_EXPORT,query):
            mode=page.locator("button:visible,label:has(input[type=radio]):visible").evaluate_all(r"""(nodes,pattern)=>nodes
                .filter(b=>b.matches('.active,.on,.selected,[aria-pressed=true],[aria-selected=true]')||b.querySelector('input:checked'))
                .map(b=>b.innerText.trim()).find(t=>new RegExp(pattern).test(t))""",QUOTE_MODES)
            if mode:
                out["initial_quote_mode"]="raw" if mode.startswith(("原始","不复权")) else "adjusted"
        if screens is not None:
            page.screenshot(path=screens/(run_id+".png"),timeout=5000)
        if "跳空" in base["header"]:
            out["clicked_event_markers"]=probe_event_controls(page)
        plot=page.locator("canvas:visible").first
        if page.locator("canvas:visible").count()==1 and (cold:=cold_canvas_resize(page,plot)):
            out["cold_canvas_render"]=cold
        out["expanded_details"]=probe_folded_tables(page)
        if plot.count():
            plot.scroll_into_view_if_needed()
            b=plot.bounding_box()
            if b and b["width"]>0:
                canvas=plot.element_handle(timeout=1800)
                markers=canvas.evaluate(PLOT_STATE)["marker_positions"]
                if markers:
                    out["clicked_canvas_markers"]=probe_canvas_markers(page,plot,markers)
                errors_before_hover=len(errors)
                out["hover_observed"],out["hover_sources"]=hover_samples(page,plot,b)
                if new_errors:=errors[errors_before_hover:]:
                    out["hover_errors"]=new_errors
                initial_hover_dates=probe_hover_dates(page,plot,b)
                units=page.locator("canvas:visible").evaluate_all(r"""nodes=>nodes.flatMap(el=>
                    (window.__klineDrawText?.get(el)||[]).map(([label])=>label).filter(label=>
                    /^成交量\s*[（(]\s*(?:万|亿)?[手股]\s*[）)]$/.test(label)))""")
                if units:
                    out["volume_axis_labels"]=list(dict.fromkeys(units))
                linked=bool(re.search(r"准星|同步|联动",query) and re.search(r"副图|量能|成交量",query))
                if linked and (crosshair:=probe_crosshair(page,plot)):
                    out["crosshair_action"]=crosshair
                page.mouse.move(b["x"]+b["width"]*.60,b["y"]+b["height"]*.35)
                frames(page)
                before=page.evaluate(STATE)["hashes"]
                before_plot=canvas.evaluate(PLOT_STATE)
                error_count=len(errors)
                page.mouse.wheel(0,-600)
                frames(page)
                after=page.evaluate(STATE)["hashes"]
                out["wheel_canvas_changed"]=bool(before and after and before!=after)
                after_plot=canvas.evaluate(PLOT_STATE)
                wheel_count=1
                while (wheel_count<3 and after_plot["painted_samples"] and len(errors)==error_count
                       and len(before_plot["axis_dates"])>=2 and before_plot["axis_dates"]==after_plot["axis_dates"]):
                    page.mouse.wheel(0,-600)
                    frames(page)
                    after_plot=canvas.evaluate(PLOT_STATE)
                    wheel_count+=1
                out["wheel_action"]={"before":before_plot,"after":after_plot,"new_errors":errors[error_count:],"attempts":wheel_count}
                if after_plot["painted_samples"] and len(errors)==error_count:
                    baseline={"edge_dates":initial_hover_dates,"axis_dates":before_plot["axis_dates"]}
                    narrowed=chart_window(page,plot)
                    out["wheel_action"]["edge_hover_dates"]={"before":initial_hover_dates,"after":narrowed["edge_dates"]}
                    out["wheel_action"]["zoom_observed"]=zoomed(narrowed,baseline)
                    if out["wheel_action"]["zoom_observed"] and (zoom_box:=plot.bounding_box()):
                        out["zoom_hover_observed"],_=hover_samples(page,plot,zoom_box)
                    if pan:=probe_pan(page,plot,narrowed,baseline):
                        out["pan_action"]=pan
                    after_pan=pan["after"] if pan else narrowed
                    if re.search(r"底部时间轴|拖动时间轴|拉动时间轴",query):
                        out["timeline_action"]=probe_pan(page,plot,after_pan,baseline,.94)
                    if slider:=probe_slider(page,plot,after_pan,out["wheel_action"]["zoom_observed"],linked):
                        out["slider_action"]=slider
                page.reload(wait_until="load",timeout=10000)
                frames(page)
                if zoom:=probe_zoom_controls(page,plot,chart_window(page,plot)):
                    out["zoom_controls"]=zoom
                    if not zoom.get("restore_observed"):
                        page.reload(wait_until="load",timeout=10000)
                        frames(page)
                    if (zoom.get("zoom_observed") and not out.get("pan_action",{}).get("translation_observed")
                            and re.search(r"平移|拖拽|拖动",query)):
                        button=page.get_by_role("button",name=zoom["zoom_control"],exact=True).filter(visible=True).first
                        if button.count():
                            button.click(timeout=1500)
                            frames(page)
                            narrower=chart_window(page,plot)
                            moved=probe_pan(page,plot,narrower,zoom["before"])
                            if moved:
                                out["pan_action"]={**moved,"zoom_setup":"button"}
                            if not out.get("slider_action"):
                                slider=probe_slider(page,plot,moved["after"] if moved else narrower,
                                                    zoomed(narrower,zoom["before"]),linked)
                                if slider:
                                    out["slider_action"]=slider
                            page.reload(wait_until="load",timeout=10000)
                            frames(page)
                out["brush_states"]=probe_brush(page,plot)
                if out["brush_states"]:
                    page.reload(wait_until="load",timeout=10000)
                    frames(page)
        buttons=[x[1] for x in controls if x[0] not in {"SELECT","INPUT"}]
        months=[x for x in buttons if re.fullmatch(r"(?:20\d{2}[-/年])?\s*\d{1,2}\s*月?",x)]
        reset=next((x for x in buttons if x.startswith(("整段","全区间","全量","全部","全段"))),None)
        targets=[]
        if len(months)>=2:
            targets=[months[len(months)//3],months[-1]]+([reset] if reset else [])
        else:
            targets=[x for x in buttons if re.fullmatch(r"日线|周线|前复权报价|原始报价|归一化走势|回撤[（(]水下曲线[）)]|按月",x)][:4]
        states=[]
        def snapshot(action):
            frames(page)
            cur=page.evaluate(STATE)
            state={"button":action,"hashes":cur["hashes"],"header":cur["header"][:750],"tables":cur["tables"][:1]}
            if action=="周线" and plot.count():
                plot.scroll_into_view_if_needed(timeout=1600)
                box=plot.bounding_box(timeout=1600)
                if box:
                    state["hover_samples"]=[]
                    for fraction in (.07,.50,.91):
                        page.mouse.move(box["x"]+box["width"]*fraction,box["y"]+box["height"]*.38)
                        frames(page)
                        state["hover_samples"].extend(x[0] for x in hover_reading(page,plot)[0][:1])
            states.append(state)

        def press(name):
            if not name:
                return False
            try:
                page.get_by_text(name,exact=True).filter(visible=True).first.click(timeout=1400)
                return True
            except Exception:
                try:
                    page.get_by_role("button",name=name,exact=True).first.click(timeout=1200)
                    return True
                except Exception:
                    return False

        for name in targets:
            if press(name):
                snapshot(name)
        if re.search(PRICE_EXPORT,query):
            labels=page.locator("label:has(input[type=radio]):visible").all_inner_texts()
            quote_controls=[*buttons,*[label.strip() for label in labels]]
            out["quote_exports"]=probe_quote_exports(page,quote_controls,press)
            if "差值" in query:
                out["quote_lookup"]=probe_quote_lookup(page,out["quote_exports"])

        if not months:
            monthly=next((x for x in buttons if "按月" in x),None)
            press(monthly)
            for select in page.locator("select:visible").all():
                opts=select.locator("option").evaluate_all("(xs)=>xs.map(x=>[x.value,x.innerText])")
                month_options=[(v,t) for v,t in opts if re.search(r"20\d{2}[-/]\d{2}",t)]
                if len(month_options)<2:
                    continue
                for v,t in (month_options[1],month_options[len(month_options)//2]):
                    select.select_option(value=v,timeout=1600)
                    snapshot("select "+t)
                if press(reset):
                    snapshot(reset)
                break

        page.set_viewport_size({"width":900,"height":760})
        frames(page)
        out["narrow_dom"] = page.evaluate("""() => {
            const xs=[...document.querySelectorAll('button,h1,h2,label')].filter(e=>e.getClientRects().length);
            const clipped=xs.filter(e=>{const r=e.getBoundingClientRect();return r.right>innerWidth+4||r.left<-4;})
              .slice(0,7).map(e=>e.innerText.slice(0,48));
            return {viewport:innerWidth,page_width:document.documentElement.scrollWidth,clipped_controls_or_headings:clipped};
        }""")
        out.update(click_states=states,errors=errors,failed_requests=blocked[:8],
                   canvas_label_same_color=page.evaluate("() => Array.from(window.__klineCanvasAudit?.values() || []).slice(0,8)"))
        return out
    except Exception as e:
        out.update(probe_failure=str(e).splitlines()[0][:180],errors=errors,failed_requests=blocked[:8])
        return out
    finally:
        page.close()


def capture_delivery(context, f, run_id, target_screens, visual_root, query, position):
    evidence=browser_observation(context,f,run_id,target_screens,query)
    if visual_root is not None and evidence.get("initial",{}).get("hashes"):
        page=context.new_page()
        try:
            page.goto(f.as_uri(),wait_until="load",timeout=10000)
            settle(page)
            evidence["visual_screens"]=capture_visual_states(
                page,visual_root.parent,visual_root/run_id/str(position),query,(PlaywrightError,TimeoutError))
        except (OSError, PlaywrightError) as error:
            evidence["visual_error"]=type(error).__name__
        finally:
            page.close()
    return evidence


def gather_batch(dataset, items, screens, visual_root=None):
    with sync_playwright() as pw:
        chromium=os.environ.get("KLINE_CHROMIUM_EXECUTABLE")
        browser_options={"executable_path":chromium} if chromium else {"channel":"msedge"}
        browser=pw.chromium.launch(headless=True,**browser_options)
        ctx=browser.new_context(offline=True,viewport={"width":1440,"height":900})
        ctx.route(re.compile(r"^https?://"),lambda route:route.abort())
        ctx.add_init_script("("+CANVAS_AUDIT+")()")
        for r in items:
            id=r["run_id"]; qid=r["query_id"]
            workspace=inside(dataset,r["path"])/"workspace"
            query=(dataset/"queries"/f"{qid}.txt").read_text("utf-8-sig")
            declared=r["delivered_files"]
            row={"run_id":id,"query_id":qid,"primary":r.get("first_delivered",False),"declared":declared,
                 "delivery_samples":delivery_samples(workspace,declared)}
            paths=[inside(workspace,n) for n in declared if n.lower().endswith(".html")]
            row["html"]={}
            for position,f in enumerate(paths):
                name=str(f.relative_to(workspace))
                if not f.is_file():
                    row["html"][name]={"missing":True}
                    continue
                target_screens=screens if r.get("first_delivered") and f==paths[0] else None
                if "单文件" in query:
                    with tempfile.TemporaryDirectory() as temp:
                        temp_f=Path(temp)/f.name
                        shutil.copyfile(f,temp_f)
                        evidence=capture_delivery(ctx,temp_f,id,target_screens,visual_root,query,position)
                else:
                    evidence=capture_delivery(ctx,f,id,target_screens,visual_root,query,position)
                row["html"][name]={"sha256":hashlib.sha256(f.read_bytes()).hexdigest(),**evidence}
            selected_windows={tuple(state["selected_dates"]) for h in row["html"].values() for state in h.get("brush_states",[])
                              if state["selected_dates"]}
            if selected_windows:
                row["delivery_selected_windows"]=delivery_brush_windows(workspace,declared,sorted(selected_windows),query)
            weekly_hover_dates={d for h in row["html"].values() for state in h.get("click_states",[])
                if state["button"]=="周线" for text in state.get("hover_samples",[]) for d in re.findall(DATE,text)}
            hover_days=sorted({d[0] for h in row["html"].values() for field in ("hover_observed","zoom_hover_observed")
                              for _,tips in h.get(field,[]) for tip in tips[:1]
                              if (d:=re.search(DATE,tip[0]))})
            lookup_days={obs["requested_date"] for h in row["html"].values() for obs in h.get("quote_lookup",[])}
            row["market"]=values_and_provenance(workspace,query,qid,sorted(selected_windows),weekly_hover_dates,
                                                sorted(set(hover_days)|lookup_days),declared,(dataset,id))
            yield row
        browser.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--query",action="append")
    parser.add_argument("--jobs",type=int,default=4)
    parser.add_argument("--visual-screens",action=argparse.BooleanOptionalAction,default=True,
                        help="save visual rubric screenshots from multiple states (default: enabled)")
    args=parser.parse_args()
    root=args.dataset.resolve()
    rows=[r for r in read(root/"index.json") if not args.query or r["query_id"] in args.query]
    args.out.mkdir(parents=True,exist_ok=True)
    screens=args.out/"screens"
    screens.mkdir(exist_ok=True)
    visual_root=args.out/"visual_screens" if args.visual_screens else None
    def worker(batch):
        for row in gather_batch(root,batch,screens,visual_root):
            write_file(args.out/(row["run_id"]+".json"),row)
    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(worker,[rows[i::args.jobs] for i in range(args.jobs)]))
    print(f"{len(rows)} rollout evidence files")


if __name__=="__main__":
    main()
