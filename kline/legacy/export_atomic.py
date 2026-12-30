"""Publish portable local links alongside the previous dashboard."""
import json
import os
from urllib.parse import quote
from kline.scoring.atomic import ROOT, OUT, queries, read
from kline.legacy.judge_atomic import validate

HERE = OUT / "dashboard"
DELIVERY = "pangu_stage2_kline_delivery_20261208"


def relative(path):
    return quote(os.path.relpath(path, HERE).replace(os.sep, "/"))


def export(dataset):
    data = queries()
    for query in data:
        rules = read(OUT/"rules"/(query["id"]+".json"))
        query["rules"] = rules
        for run in query["runs"]:
            folder = OUT/"release"/run["run_id"]
            result = read(folder/"result.json")
            if "visual_review" not in result:
                raise ValueError(f"Missing visual review for {run['run_id']}")
            if any(not (folder/(name+".png")).is_file() for name in result["images"]):
                raise ValueError(f"Missing image for {run['run_id']}")
            if result["rules"] != rules or validate(result["rows"], rules) != result["score"]:
                raise ValueError(run["run_id"])
            run.update({key:result[key] for key in ("rows","score","model")})
            run["shots"] = {name:relative(folder/(name+".png")) for name in result["images"]}
            observations = read(folder/"tools.json")["observations"]
            run["actions"] = {key:value[0] for key,value in observations.items() if isinstance(value,list)}
            run["actions"].update(D="主图细节 · 1.5 倍像素密度", N="窄屏 · 760px", E0="默认页 · 1440px")
            run["links"] = [relative(dataset/"tasks"/run["run_id"]/"workspace"/name) for name in run["pages"]]
            run["receipt"] = relative(folder/"result.json")
    template = (ROOT/"evaluation/harness_follow_up/dashboard/index.html").read_text("utf8")
    template = (template.replace("39 金融 Harness", "原子规则 · Agent 评测")
                .replace("两级评测", "原子项评测").replace("39 金融 harness", "金融 harness")
                .replace('href="harness.css"', 'href="../../harness_follow_up/dashboard/harness.css"')
                .replace("../../1214_rl_iteration/dashboard/app.js", "app.js")
                .replace("attention","loss").replace("有待核","有扣分").replace("capped","visual")
                .replace("有封顶","遮挡").replace("Rubrics 示例","逐项判分")
                .replace('<a href="#generation">Rubrics 生成</a>',""))
    HERE.mkdir(exist_ok=True)
    (HERE/"index.html").write_text(template,"utf8")
    (HERE/"data.js").write_text("window.ATOMIC = "+json.dumps(data,ensure_ascii=False)+";","utf8")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=type(ROOT), default=ROOT.parent/"1209-SFTcheckpoint-rollout"/DELIVERY/DELIVERY)
    export(parser.parse_args().dataset)
