"""Publish the blind visual reassessment alongside the frozen combined dashboard."""
from collections import Counter
from itertools import combinations
from statistics import mean, median
import json

from kline.legacy.visual_three import DEST, SOURCE, dataset, read, save, validate

HERE = SOURCE.parent/"three_level"


def metrics(groups):
    pairs = [a-b for scores in groups for a,b in combinations(scores,2)]
    scores = [s for group in groups for s in group]
    return dict(average=mean(scores), full=scores.count(100),
                spread=mean(max(group)-min(group) for group in groups),
                distance=mean(map(abs,pairs)), median=median(map(abs,pairs)),
                ties=pairs.count(0)), pairs


def publish():
    queries,library = dataset()
    groups = {"previous":[], "binary":[], "three":[]}
    histogram = Counter()
    repeat_changes = []
    for q in queries:
        subjective = q["rules"]["subjective"]
        offset = len(q["rules"]["objective"])
        for series in groups.values():
            series.append([])
        for run in q["runs"]:
            tid = run["run_id"]
            record = read(DEST/"visual"/(tid+".json"))
            assert record["rules"]==subjective
            validate(record["rows"],subjective)
            prior = run["rows"]
            old = prior[offset:]
            run["previousVisual"] = old
            run["previousScore"] = run["score"]
            run["rows"] = prior[:offset]+record["rows"]
            assert all(x[0] in (0,1) for x in prior[:offset])
            run["score"] = sum(x[0] for x in run["rows"])/len(prior)
            run["visualShots"] = record["shots"]
            histogram.update(row[0] for row in record["rows"])
            binary = sum(x[0]==1 for x in prior)/len(prior)
            for name,value in (("previous",run["previousScore"]),("binary",binary),("three",run["score"])):
                groups[name][-1].append(round(value*100,10))
            if q["ticker"]=="WMT":
                repeat = read(DEST/"repeat"/(tid+".json"))
                assert repeat["digest"]==record["digest"]
                run["repeat"] = repeat["rows"]
                for i,(a,b) in enumerate(zip(record["rows"],repeat["rows"],strict=True)):
                    if a[0]!=b[0]:
                        repeat_changes.append([tid,i+1,a[0],b[0]])
            run["receipt"] = "../../three_level/results/"+tid+".json"
            save(DEST/"results"/(tid+".json"),dict(rules=q["rules"],rows=run["rows"],
                 score=run["score"],visual=record,previousScore=run["previousScore"]))
    summary = {}
    old_pairs = metrics(groups["previous"])[1]
    for name,values in groups.items():
        summary[name],pairs = metrics(values)
        summary[name]["reversals"] = sum(a*b<0 for a,b in zip(old_pairs,pairs))
    summary["visual"] = dict(histogram)
    summary["repeat_changes"] = repeat_changes
    summary["queries"] = {q["title"]: [round(max(values[i])-min(values[i]),2)
        for values in groups.values()] for i,q in enumerate(queries)}
    save(DEST/"summary.json",summary)
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    HERE.mkdir(exist_ok=True)
    page = (SOURCE/"index.html").read_text("utf8").replace("合并版评测","三档视觉重评").replace("覆盖复核","三档视觉")
    page = page.replace('<a href="#comparison">规则变化</a>','<a href="#visual">视觉重评</a>')
    (HERE/"index.html").write_text(page,"utf8")
    js = "window.ATOMIC = "+json.dumps(queries,ensure_ascii=False)+";\nwindow.SCREENING = "+library
    (HERE/"data.js").write_text(js+"\nwindow.THREE = "+json.dumps(summary,ensure_ascii=False)+";","utf8")


if __name__=="__main__":
    publish()
