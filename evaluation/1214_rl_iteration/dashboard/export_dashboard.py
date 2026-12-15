"""Export the frozen rubric evaluation snapshot for the local, buildless dashboard."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
BATCH = HERE.parent
LABELS = {
    "kline_08": ("亚马逊", "AMZN"), "kline_extra_K02": ("南山铝业", "600219.SH"),
    "kline_extra_K04": ("NextEra Energy", "NEE"), "kline_extra_K10": ("广合科技", "001389.SZ"),
    "kline_05": ("沃尔玛", "WMT"), "kline_extra_K01": ("儒意电影", "002739.SZ"),
    "kline_extra_K03": ("中国通号", "688009.SH"), "kline_07": ("耐克", "NKE"),
    "kline_09": ("特斯拉", "TSLA"), "kline_01": ("苹果", "AAPL"),
    "kline_02": ("微软", "MSFT"), "kline_04": ("英伟达", "NVDA"),
    "kline_10": ("摩根大通与美国银行", "JPM / BAC"), "kline_extra_K05": ("光环新网", "300383.SZ"),
    "kline_extra_K06": ("中金岭南", "000060.SZ"), "kline_extra_K07": ("美年健康", "002044.SZ"),
    "kline_extra_K08": ("君正集团", "601216.SH"), "kline_extra_K09": ("烽火通信", "600498.SH"),
}


@lru_cache
def read(name):
    return json.loads((BATCH / name).read_text(encoding="utf-8-sig"))


def find_evidence(run_id, expected_hash):
    for folder in sorted(BATCH.glob("*_evidence")):
        path = folder / f"{run_id}.json"
        if path.is_file() and sha256(path.read_bytes()).hexdigest() == expected_hash:
            return folder, read(path.relative_to(BATCH).as_posix())
    return None, {}


def export_run(run_id, record, expected_rubric_hash):
    receipt = read(record["receipt"])
    row = next(x for x in receipt["scores"] if x["score"]["run_id"] == run_id)
    if row["score"] != record["score"] or receipt["rubrics_sha256"] != expected_rubric_hash:
        raise ValueError(f"Mismatched score or rubric: {run_id}")
    folder, evidence = find_evidence(run_id, receipt["evidence_sha256"].get(run_id))
    shots = []
    if folder:
        files = {(artifact, shot["sha256"]): shot["file"]
                 for artifact, html in evidence["html"].items()
                 for shot in html.get("visual_screens", [])}
        for shot in row.get("vision_review", {}).get("screenshots", []):
            relative = files.get((shot.get("artifact"), shot["sha256"]))
            if relative:
                path = folder / relative
                if path.is_file() and sha256(path.read_bytes()).hexdigest() == shot["sha256"]:
                    shots.append({"id": shot["id"], "state": shot["state"],
                                  "url": "../" + quote(path.relative_to(BATCH).as_posix())})
    judgement = row["judgement"]
    return {
        **row["score"], "items": {**judgement["gates"], **judgement["items"]},
        "files": evidence.get("declared", []), "screenshots": shots,
        "receipt": "../" + quote(record["receipt"]),
    }


def main():
    audit = read("audit_summary.json")
    queries = []
    for group, bundles_name, map_name, trace_names in (
        ("dev", "dev_verified_rubrics.json", "dev_verified_map.json",
         ("dev_generation.json", "nee_generation.json")),
        ("holdout", "holdout_final_rubrics.json", "holdout_final_map.json",
         ("holdout_generation.json",)),
    ):
        tasks = {t["query_id"]: t for t in read(map_name)["tasks"]}
        traces = {t["task_id"]: t for name in trace_names for t in read(name)["tasks"]}
        for bundle in read(bundles_name):
            query_id = bundle["task_id"]
            task = tasks[query_id]
            office = bundle["rubrics_optimized"]
            digest = sha256(json.dumps(office, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            if digest != task["rubrics_sha256"]:
                raise ValueError(f"Mismatched rubric: {query_id}")
            positions = {item["office_index"]: item for item in task["items"]}
            positions.update({i: {"id": key, "dimension": "delivery"}
                              for key, i in task["gate_positions"].items()})
            rubric = [{**item, **{k: v for k, v in positions[i].items() if k != "office_index"}}
                      for i, item in enumerate(office)]
            trace = traces[query_id]
            runs = [export_run(run_id, rec, digest) for run_id, rec in sorted(audit[group]["runs"].items())
                    if rec["score"]["query_id"] == query_id]
            title, ticker = LABELS.get(query_id, (query_id, ""))
            queries.append({
                "id": query_id, "group": group, "title": title, "ticker": ticker,
                "query": bundle["query"], "rubrics": rubric, "runs": runs,
                "rubricSource": "../" + bundles_name, "traceSource": "../" + (
                    "nee_generation.json" if query_id == "kline_extra_K04" else trace_names[0]),
                "generation": {
                    "calls": [call["stage"] for call in trace["calls"]],
                    "searches": len(trace["serper"]),
                    "requirements": [r["requirement"] for r in trace["breakdown"]["requirements"]],
                    "references": trace.get("selected_references", []),
                },
            })
    payload = {
        "batch": "2026-12-14",
        "rubricVersion": read("dev_verified_map.json")["rubric_version"],
        "queries": queries,
    }
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    (HERE / "data.js").write_text(f"window.RUBRIC_DATA = {data};\n", encoding="utf-8")
    print(f"{len(queries)} queries, {sum(len(q['runs']) for q in queries)} rollouts")


if __name__ == "__main__":
    main()
