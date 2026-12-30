"""Compile agent evidence into non-overlapping score units and the comparison dashboard."""
import json
from statistics import mean
from urllib.parse import quote
import os
import re
from kline.scoring.atomic import OUT, ROOT, queries, read, save
from kline.legacy.screen_local import BASE, DATA
from kline.legacy.judge_atomic import validate

HERE = BASE/"dashboard"
WORK = BASE/"screen_v10"
# All members of a single display contract must pass. Algorithms remain separate.
PAIRS = {
    "02":[(13,14),(23,24),(25,26)], "04":[(7,8),(21,22)],
    "05":[(6,7),(20,21)], "07":[(12,13),(14,15),(16,17),(31,32)],
    "08":[(6,7),(8,9),(17,18),(27,28)], "09":[(13,14),(17,18)],
    "K01":[(6,7),(12,14),(15,16),(20,21)], "K02":[(6,7),(14,15),(17,18),(21,23),(45,46)],
    "K03":[(15,16)], "K04":[(16,17)], "K08":[(23,24),(31,32),(46,48),(50,51)],
    "K09":[(8,9),(10,12),(13,14),(17,18),(21,22)], "K10":[(14,15),(33,34)]
}
SIGNALS = [
    "日期标签裁切","文字压住蜡烛","静态文字交叠次数","绘图结构识别不足","空心实体候选",
    "小视口文字裁切","常规视口文字裁切","文字压住数据柱","页面运行错误","浮窗越界",
    "静态文字交叠面积","悬停文字交叠","两种视口均无悬停反馈"
]


def link(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    return quote(os.path.relpath(path,HERE).replace(os.sep,"/"))


def compact(spec,key):
    objective = spec["rules"]["objective"]
    members = spec["members"]
    spans = list(PAIRS[key])
    for i,text in enumerate(spec["atomic"],1):
        if "区间始于" in text or "起始日期为" in text:
            spans.append((i,i+1))
    plans = []
    for start,end in spans:
        ids = [members.index([n]) for n in range(start,end+1)]
        texts = [objective[n] for n in ids]
        dates = re.findall(r"\d{4}-\d{2}-\d{2}","".join(texts))
        name = "，".join(texts)
        if len(dates)==2 and ("区间始于" in name or "起始日期" in name):
            name = "观察区间为"+" 至 ".join(dates)
        if len(ids)==3:
            name = "蜡烛按开收关系着色，阳线红、阴线绿、平盘灰"
        if "MA5" in name and "MA20" in name:
            name = "主图叠加 MA5 和 MA20 均线"
        if "切换至单月份" in name:
            name = "切换月份后高低点标记更新为当月极值"
        if "最高" in name and "最低" in name:
            name = name.replace("最高价的气泡或标签，主图上具备标记区间最低价的气泡或标签","最高价与最低价的气泡或标签")
        plans.append((ids,name))
    # Remove duplicated refinements already evaluated in the same contract.
    duplicates = {"K01":["逐日表大数按题面使用千分位"],"K09":["单日涨跌幅着色独立于阴阳线配色","成交量以股为单位"]}
    covered = [i for ids,_ in plans for i in ids]
    if len(covered)!=len(set(covered)):
        raise ValueError("overlapping contracts")
    plans.extend(([i],name) for i,name in enumerate(objective)
                 if i not in covered and name not in duplicates.get(key,[]))
    plans.sort(key=lambda pair:pair[0][0])
    rules = dict(objective=[name for _,name in plans],subjective=spec["rules"]["subjective"])
    mapping = [[v for i in ids for v in members[i]] if ids[0]<len(members) else [] for ids,_ in plans]
    assert sorted(sum(mapping,[]))==list(range(1,len(spec["atomic"])+1))
    return plans,rules,mapping


def publish():
    HERE.mkdir(parents=True,exist_ok=True)
    data = queries()
    registry = read(BASE/"engine/config/rules_v8_20261027.json")
    checks = [dict(title=title,conditions=rule["all"]) for title,rule in zip(SIGNALS,registry["rules"],strict=True)]
    save(BASE/"library.json",dict(version=registry["version"],checks=checks))
    for q in data:
        key = q["id"]
        spec = read(BASE/"final"/(key+".json"))
        plans,rules,mapping = compact(spec,key.split("_")[-1])
        q.update(rules=rules,mapping=mapping,atomic=spec["atomic"],old=spec["old"])
        save(BASE/"published"/(key+".json"),dict(rules=rules,mapping=mapping))
        for run in q["runs"]:
            tid = run["run_id"]
            folder = OUT/"release"/tid
            previous = read(folder/"result.json")
            result = read(BASE/"results"/(tid+".json"))
            if result["rules"]!=spec["rules"] or validate(result["rows"],spec["rules"])!=result["score"]:
                raise ValueError(tid)
            rows = []
            for indices,_ in plans:
                parts = [result["rows"][i] for i in indices]
                rows.append([min(v for v,_ in parts),"；".join(dict.fromkeys(e for _,e in parts))])
            rows.extend(result["rows"][len(spec["rules"]["objective"]):])
            score = validate(rows,rules)
            receipt = BASE/"published"/(tid+".json")
            save(receipt,dict(rules=rules,rows=rows,score=score,model=result["model"],before=previous["score"]))
            run.update(rows=rows,score=score,model=result["model"],before=previous["score"],receipt=link(receipt))
            run["links"] = [link(DATA/"tasks"/tid/"workspace"/name) for name in run["pages"]]
            run["shots"] = {name:link(folder/(name+".png")) for name in previous["images"]}
            capture = WORK/"capture"/tid
            for image in sorted(capture.glob("*.png")):
                run["shots"][image.stem]=link(image)
            actions = read(folder/"tools.json")["observations"]
            run["actions"] = {k:v[0] for k,v in actions.items() if isinstance(v,list)}
            run["actions"].update(D="主图细节",E0="默认页",N="窄屏主图")
            for name,obs in result.get("selection",{}).items():
                run["shots"][name]=link(BASE/"selection"/tid/(name+".png"))
                run["actions"][name]=obs[0]
            run["screen"] = {k:result[k] for k in ("decision","matches","reasons","signals")}
            if read(WORK/"results/items"/(tid+".json"))["corrected"]["decision"]!=result["decision"]:
                raise ValueError("screening result mismatch "+tid)
            run["screen"]["report"] = link(WORK/"results/items"/(tid+".json"))
            run["screen"]["titles"] = [check["title"] for check in checks if any(
                match["rule"].startswith(check["conditions"][0]["f"]+"<") or
                match["rule"].startswith(check["conditions"][0]["f"]+">") for match in result["matches"])]
    template = (OUT/"dashboard/index.html").read_text("utf8")
    template = template.replace("原子规则 · Agent 评测","覆盖复核 · Agent 评测").replace("原子项评测","合并版评测")
    template = template.replace('src="app.js"', 'src="../../atomic/dashboard/app.js"')
    template = template.replace('<a href="#criteria">','<a href="#comparison">规则变化</a><a href="#screen">脚本质检</a><a href="#criteria">')
    (HERE/"index.html").write_text(template,"utf8")
    script = "window.ATOMIC = "+json.dumps(data,ensure_ascii=False)+";\n"
    script += "window.SCREENING = "+json.dumps(checks,ensure_ascii=False)+";"
    (HERE/"data.js").write_text(script,"utf8")
    print("mean",mean(r["score"] for q in data for r in q["runs"]))


if __name__=="__main__":
    publish()
