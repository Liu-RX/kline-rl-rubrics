"""Export the accepted QC regression for the buildless K-line dashboard."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
BATCH = HERE.parent
RELEASE = BATCH / "verified"
EVIDENCE = BATCH / "evidence_release"
SCORES = RELEASE / "scores_accepted"
sys.path.insert(0, str(BATCH.parents[1]))
from kline.generation.kline_qc_coverage import CHECKS

LABELS = {
    "kline_05": ("沃尔玛", "WMT"),
    "kline_08": ("亚马逊", "AMZN"),
    "kline_extra_K04": ("NextEra Energy", "NEE"),
    "kline_extra_K02": ("南山铝业", "600219.SH"),
    "kline_extra_K01": ("儒意电影", "002739.SZ"),
    "kline_extra_K10": ("广合科技", "001389.SZ"),
}
CHECK_BY_ID = {check.id: check for check in CHECKS}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def url(path):
    return "../" + quote(path.relative_to(BATCH).as_posix())


def collect_screenshots(evidence, vision):
    files = {(artifact, shot["state"], shot["sha256"]): shot["file"]
             for artifact, html in evidence["html"].items()
             for shot in html.get("visual_screens", [])}
    screenshots = []
    for kind, key in (("model", "screenshots"), ("probe", "qc_additional_screenshots")):
        for shot in vision.get(key, []):
            path = (EVIDENCE / files[shot["artifact"], shot["state"], shot["sha256"]]).resolve()
            if not path.is_relative_to(EVIDENCE) or sha256(path.read_bytes()).hexdigest() != shot["sha256"]:
                raise ValueError(f"Screenshot does not match the evidence record: {path}")
            screenshots.append({
                "id": shot["id"], "state": shot["state"], "url": url(path),
                "width": shot["viewport"]["width"], "kind": kind,
            })
    return sorted(screenshots, key=lambda s: int(s["id"][1:]))


def export_run(row, receipt_path, receipt, regressions):
    run_id = row["score"]["run_id"]
    evidence = EVIDENCE / f"{run_id}.json"
    if sha256(evidence.read_bytes()).hexdigest() != receipt["evidence_sha256"][run_id]:
        raise ValueError(f"Evidence does not match the accepted receipt: {run_id}")
    evidence = read(evidence)
    vision = row["vision_review"]
    judgement = row["judgement"]
    vision_model = next((call["model"] for call in reversed(vision["calls"]) if call["status"] == "ok"), None)
    return {
        **row["score"], "items": {**judgement["gates"], **judgement["items"]},
        "files": evidence["declared"], "screenshots": collect_screenshots(evidence, vision),
        "visionModel": vision_model, "receipt": url(receipt_path),
        "qcFindings": row["qc_audit"]["confirmed_defects"], "regressions": regressions,
    }


def main():
    acceptance = read(RELEASE / "acceptance.json")
    spec = read(RELEASE / "reward_map.json")
    tasks = {task["query_id"]: task for task in spec["tasks"]}
    traces = {trace["task_id"]: trace for trace in read(RELEASE / "generation.json")["tasks"]}
    grouped_checks = defaultdict(list)
    for check in acceptance["tested_defects_and_controls"]:
        grouped_checks[check["run_id"]].append({"title": check["defect_or_control"], "met": check["met"]})

    queries = []
    for bundle in read(RELEASE / "rubrics.json"):
        query_id = bundle["task_id"]
        task = tasks[query_id]
        office = bundle["rubrics_optimized"]
        rubric_hash = sha256(json.dumps(office, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        receipt_path = SCORES / f"{query_id}.json"
        receipt = read(receipt_path)
        if rubric_hash != task["rubrics_sha256"] or rubric_hash != receipt["rubrics_sha256"]:
            raise ValueError(f"Rubric does not match the accepted score: {query_id}")

        positions = {item["office_index"]: item for item in task["items"]}
        positions.update({i: {"id": key, "dimension": "delivery"} for key, i in task["gate_positions"].items()})
        rubrics = [{**item, **{k: v for k, v in positions[i].items() if k != "office_index"}}
                   for i, item in enumerate(office)]
        by_id = {item["id"]: item for item in rubrics}
        coverage = []
        for rule in task["qc_coverage"]:
            check = CHECK_BY_ID[rule["check_id"]]
            item = by_id[rule["item_id"]]
            coverage.append({
                **rule, "title": check.item or item["item"],
                "appended": item["item"] == check.item and item["anchors"].startswith(check.anchors),
            })
        stats = acceptance["queries"][query_id]
        counts = (len(rubrics), len(coverage), sum(rule["appended"] for rule in coverage))
        if counts != (stats["rubrics"], stats["check_mappings"], stats["appended_by_coverage"]):
            raise ValueError(f"Rule counts do not match acceptance: {query_id}")

        trace = traces[query_id]
        title, ticker = LABELS[query_id]
        queries.append({
            "id": query_id, "group": "dev", "title": title, "ticker": ticker,
            "query": bundle["query"], "rubrics": rubrics, "coverage": coverage,
            "runs": [export_run(row, receipt_path, receipt, grouped_checks[row["score"]["run_id"]])
                     for row in receipt["scores"]],
            "rubricSource": url(RELEASE / "rubrics.json"), "traceSource": url(RELEASE / "generation.json"),
            "generation": {
                "calls": [call["stage"] for call in trace["calls"]],
                "searches": len(trace["serper"]),
                "requirements": [r["requirement"] for r in trace["breakdown"]["requirements"]],
                "references": trace["selected_references"],
            },
        })

    runs = [run for query in queries for run in query["runs"]]
    status = Counter(r["status"] for r in runs)
    tests = acceptance["tested_defects_and_controls"]
    if dict(status) != acceptance["score_status"] or sum(len(r["regressions"]) for r in runs) != len(tests):
        raise ValueError("Displayed runs or regression checks do not match acceptance.")
    payload = {
        "batch": "2026-12-15", "rubricVersion": spec["rubric_version"],
        "judgeVersion": acceptance["judge_version"], "queries": queries,
        "defaultQuery": "kline_05", "defaultRun": "kline_05__r03",
        "qcSummary": {
            "mappings": sum(s["check_mappings"] for s in acceptance["queries"].values()),
            "appended": sum(s["appended_by_coverage"] for s in acceptance["queries"].values()),
            "passed": sum(check["met"] for check in tests), "checks": len(tests),
            "pending": status["pending"],
        },
        "sources": {"report": "../report.md", "acceptance": url(RELEASE / "acceptance.json"),
                    "summary": url(SCORES / "summary.json"), "map": url(RELEASE / "reward_map.json")},
    }
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    (HERE / "data.js").write_text(f"window.RUBRIC_DATA = {data};\n", encoding="utf-8")
    print(f"{len(queries)} queries, {len(runs)} rollouts, {len(tests)} regression checks")


if __name__ == "__main__":
    main()
