"""Build the local dashboard from the verified 39 harness evaluation receipts."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
BATCH = HERE.parent
ROOT = BATCH.parents[1]
RELEASE = BATCH.parent / "holdout_qc_iteration"
DELIVERY = "pangu_stage2_kline_delivery_20261208"
DATASET = ROOT.parent / "1209-SFTcheckpoint-rollout" / DELIVERY / DELIVERY
sys.path.insert(0, str(ROOT))

from kline.generation.kline_qc_coverage import CHECKS
from kline.scoring.score_kline import score

CHECK_BY_ID = {check.id: check for check in CHECKS}
TITLES = {
    "kline_02": ("微软", "MSFT"),
    "kline_04": ("英伟达", "NVDA"),
    "kline_05": ("沃尔玛", "WMT"),
    "kline_07": ("耐克", "NKE"),
    "kline_08": ("亚马逊", "AMZN"),
    "kline_09": ("特斯拉", "TSLA"),
    "kline_extra_K01": ("儒意电影", "002739.SZ"),
    "kline_extra_K02": ("南山铝业", "600219.SH"),
    "kline_extra_K03": ("中国通号", "688009.SH"),
    "kline_extra_K04": ("NextEra Energy", "NEE"),
    "kline_extra_K08": ("君正集团", "601216.SH"),
    "kline_extra_K09": ("烽火通信", "600498.SH"),
    "kline_extra_K10": ("广合科技", "001389.SZ"),
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def url(path):
    if not path.is_file():
        raise ValueError(f"Missing dashboard source: {path}")
    return quote(Path(os.path.relpath(path, HERE)).as_posix())


def image_url(path, expected):
    if not path.resolve().is_relative_to(BATCH) or sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Screenshot does not match the evaluation receipt: {path}")
    return url(path)


def explain_score(spec, task, judgement):
    """Attribute ordinary deductions using the scorer with the cap removed."""
    gates = [item_id for item_id, row in judgement["gates"].items() if row["rating"] == "fail"]
    if gates:
        return {"uncappedRange": None, "deductions": {},
                "limits": [{"id": item_id, "reason": "no_usable_primary_chart", "limit": 0}
                           for item_id in gates]}

    rows = judgement["items"]
    limits = [{"id": item_id, "reason": row["impact"], "limit": spec["caps"][row["impact"]]}
              for item_id, row in rows.items() if row.get("impact")]
    excluded = {item_id for item_id, row in rows.items() if row["rating"] == "blocked_by_root"}
    active = {item_id: {key: value for key, value in row.items() if key != "impact"}
              for item_id, row in rows.items() if item_id not in excluded}
    active_task = {**task, "items": [item for item in task["items"] if item["id"] not in excluded]}
    uncapped_spec = {**spec, "tasks": [active_task]}
    uncapped = {**judgement, "items": active}
    base_range = score(uncapped_spec, uncapped)["score_range"]
    deductions = {}
    for item_id, row in active.items():
        if row["rating"] not in {"partial", "fail"}:
            continue
        improved = {**uncapped, "items": {**active, item_id: {**row, "rating": "pass"}}}
        improved_upper = score(uncapped_spec, improved)["score_range"][1]
        deductions[item_id] = round(improved_upper - base_range[1], 4)
    if abs(sum(deductions.values()) - (100 - base_range[1])) > 0.002:
        raise ValueError(f"Ordinary deductions do not reconcile: {judgement['run_id']}")
    return {"uncappedRange": base_range, "deductions": deductions,
            "limits": sorted(limits, key=lambda entry: entry["limit"])}


def product_pages(artifact, dataset):
    workspace = (dataset / artifact["path"] / "workspace").resolve()
    if not workspace.is_relative_to(dataset):
        raise ValueError(f"Invalid workspace for {artifact['run_id']}")
    pages = []
    for name in artifact["delivered_files"]:
        if Path(name).suffix.lower() != ".html":
            continue
        path = (workspace / name).resolve()
        if not path.is_relative_to(workspace):
            raise ValueError(f"HTML entry leaves its workspace: {name}")
        pages.append({"name": name, "url": url(path)})
    return pages


def export_run(row, preview, receipt_path, spec, task, artifact, dataset):
    source = row["judgement"]
    before = row["score"]
    run_id = before["run_id"]
    if artifact["query_id"] != task["query_id"] or artifact["delivered_files"] != preview["files"]:
        raise ValueError(f"Artifact index does not match the evaluation: {run_id}")
    result_path = BATCH / "stage2_release" / f"{run_id}.json"
    result = read(result_path)
    judgement = result["judgement"]
    after = result["after"]
    source_hash = sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
    if (result["source_judgement_sha256"] != source_hash or result["before"] != before or
            score(spec, judgement) != after or after["run_id"] != run_id):
        raise ValueError(f"Mismatched first-stage or final score: {run_id}")

    vision = row.get("vision_review", {})
    vision_model = next((call.get("response_model", call["model"]) for call in reversed(vision.get("calls", []))
                         if call.get("status") == "ok"), None)
    screenshots = [{
        "id": shot["id"] or "B-" + shot["state"],
        "state": shot["state"], "width": shot["width"], "kind": "stage1",
        "url": image_url(BATCH / shot["path"], shot["sha256"]),
    } for shot in preview["screens"]]
    preview_ids = {shot["sha256"]: displayed["id"] for shot, displayed in zip(preview["screens"], screenshots)}
    followup = []
    for check in result["agent_checks"]:
        item_id = check["id"]
        proof = check.get("verification") or {}
        proposal = check.get("proposal") or {}
        cited = set(proof.get("citations") or proposal.get("citations") or ())
        proof_ids = []
        for state in check["states"]:
            if state["id"] not in cited or not state.get("image_sha256"):
                continue
            shot_id = f"{item_id.upper()}-{state['id']}"
            image = result_path.parent / run_id / item_id / (state["id"] + ".png")
            screenshots.append({
                "id": shot_id, "state": state["action"], "width": state.get("viewport_width"),
                "kind": "agent", "url": image_url(image, state["image_sha256"]),
            })
            proof_ids.append(shot_id)
        followup.append({
            "id": item_id, "status": check["status"], "rating": check["rating"],
            "proposal": proposal.get("rating"), "review": proof.get("rating"),
            "evidence": proof.get("evidence") or proposal.get("evidence"),
            "calls": len(check["calls"]), "screens": proof_ids,
        })
    # Keep the accepted visual explanation when deterministic QC supplied the final reason.
    final_items = judgement["items"]
    qc_hits = row.get("qc_audit", {}).get("confirmed_defects", [])
    visual_input_hashes = {shot["id"]: shot["sha256"] for shot in vision.get("screenshots", [])}
    visual_observations = {}
    accepted_qc_items = {hit["item_id"] for hit in qc_hits}.intersection(vision.get("accepted", []))
    for item_id in sorted(accepted_qc_items):
        visual = vision.get("verdicts", {}).get(item_id)
        final = final_items[item_id]
        if (visual and visual["rating"] == final["rating"] and visual["rating"] in {"partial", "fail"}
                and visual["reason"] not in final["evidence"]):
            images = [preview_ids[visual_input_hashes[image]]
                      for image in visual["images"]
                      if visual_input_hashes.get(image) in preview_ids]
            visual_observations[item_id] = {"reason": visual["reason"], "screens": list(dict.fromkeys(images))}
    return {
        **after, "items": {**judgement["gates"], **final_items},
        "before": before, "followup": followup, "unrouted": result["unrouted"],
        "scoreBreakdown": explain_score(spec, task, judgement),
        "files": preview["files"], "screenshots": screenshots,
        "productPages": product_pages(artifact, dataset),
        "visionModel": vision_model, "receipt": url(result_path), "firstReceipt": url(receipt_path),
        "qcFindings": qc_hits, "visualObservations": visual_observations,
    }


def export_queries(release, previews, artifacts, dataset):
    spec = read(release / "reward_map.json")
    tasks = {task["query_id"]: task for task in spec["tasks"]}
    traces = {trace["task_id"]: trace for trace in read(release / "generation.json")["tasks"]}
    for bundle in read(release / "rubrics.json"):
        query_id = bundle["task_id"]
        task = tasks[query_id]
        trace = traces[query_id]
        receipt_path = BATCH / "stage1" / f"{query_id}.json"
        receipt = read(receipt_path)
        office = bundle["rubrics_optimized"]
        rubric_hash = sha256(json.dumps(office, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if rubric_hash != task["rubrics_sha256"] or rubric_hash != receipt["rubrics_sha256"]:
            raise ValueError(f"Rubric does not match the evaluated version: {query_id}")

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
                "appended": bool(check.item and item["item"] == check.item and item["anchors"].startswith(check.anchors)),
            })
        title, ticker = TITLES[query_id]
        rows = sorted(receipt["scores"], key=lambda row: row["score"]["run_id"])
        runs = []
        for row in rows:
            run_id = row["score"]["run_id"]
            runs.append(export_run(row, previews[run_id], receipt_path, spec, task, artifacts[run_id], dataset))
        yield {
            "id": query_id, "group": "dev", "title": title, "ticker": ticker, "query": bundle["query"],
            "rubrics": rubrics, "coverage": coverage, "rubricSource": url(release / "rubrics.json"),
            "traceSource": url(release / "generation.json"), "mapSource": url(release / "reward_map.json"),
            "runs": runs,
            "generation": {"calls": [call["stage"] for call in trace["calls"]], "searches": len(trace["serper"]),
                           "requirements": [r["requirement"] for r in trace["breakdown"]["requirements"]]},
        }


def run_stats(scores):
    return {
        "scored": sum(row["status"] == "scored" for row in scores),
        "pending": sum(row["status"] == "pending" for row in scores),
        "unknown": sum(len(row["unknown"]) for row in scores),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET, help="original K-line delivery directory")
    dataset = parser.parse_args().dataset.resolve()
    artifacts = {row["run_id"]: row for row in read(dataset / "index.json")}
    previews = {row["run_id"]: row for row in read(BATCH / "evidence_preview/manifest.json")}
    queries = [query for name in ("release_original_dev", "release_dev")
               for query in export_queries(RELEASE / name, previews, artifacts, dataset)]
    queries.sort(key=lambda query: (query["id"] != "kline_extra_K02", query["id"]))
    runs = [run for query in queries for run in query["runs"]]
    baseline = run_stats([run["before"] for run in runs])
    final = run_stats(runs)
    checks = [check for run in runs for check in run["followup"]]
    summary = read(BATCH / "stage2_release/summary.json")
    verification = read(BATCH / "verification_release.json")
    if (set(previews) != {run["run_id"] for run in runs} or len(runs) != summary["products"] or
            baseline["pending"] != summary["before_pending"] or final["pending"] != summary["after_pending"] or
            len(checks) != summary["agent_items"] or sum(c["status"] == "verified" for c in checks) != summary["verified_items"]
            or sum(c["calls"] for c in checks) != summary["calls"] or verification["verification"] != "passed"):
        raise ValueError("Export does not match the verified batch.")

    unconfirmed = Counter(c["status"] for c in checks if c["status"] != "verified")
    payload = {
        "batch": "2026-12-15", "rubricVersion": read(RELEASE / "release_dev/reward_map.json")["rubric_version"],
        "judgeVersion": read(BATCH / "stage1/summary.json")["version"],
        "defaultQuery": "kline_extra_K02", "defaultRun": "kline_extra_K02__r02", "queries": queries,
        "qcSummary": {"mappings": sum(len(q["coverage"]) for q in queries),
                      "appended": sum(c["appended"] for q in queries for c in q["coverage"])},
        "harness": {"baseline": baseline, "final": final, "summary": summary, "commit": "b366e7c",
                    "unconfirmed": dict(unconfirmed)},
        "sources": {
            "report": url(BATCH / "report.md"), "summary": url(BATCH / "stage2_release/summary.json"),
            "verification": url(BATCH / "verification_release.json"),
            "workflow": url(ROOT / "kline_harness/README.md"),
        },
    }
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    (HERE / "data.js").write_text(f"window.RUBRIC_DATA = {data};\n", encoding="utf-8")
    pages = sum(len(run["productPages"]) for run in runs)
    print(f"{len(queries)} queries, {len(runs)} products, {pages} HTML pages, {len(checks)} follow-up items")


if __name__ == "__main__":
    main()
