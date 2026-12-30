"""Compare independent observations with the rubric and the production verdict."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from kline.generation.generate_kline_rubrics_llm import Services, model_json, read_json, write_file

PROMPT = """你复核同一题的各份产物。独立观察提供质检 K 与用户要求 Q 的逐项观察、候选问题和可核证理由。另给实际 rubric 与最终 judge 判分。
逐条对照 independent_issues。输出每条原候选问题的对应 rubric ID、最能解释差异的一个 verdict 和依据。
caught 表示对应问题已具体扣分，其他原因扣分不算 caught。missing_rubric 表示没有可明确承接该质量缺陷的 criterion。missed_judge 表示有适用判据和同状态已验证的实际问题，但最终未判出或严重度明显不足。capture_gap 表示问题的关键状态/数据实际缺证。unsubstantiated 表示观察本身不足，或规则与题面都不要求。对于真正有证据的误扣另返回 false_deductions。
原生质检是独立检查线索。运行时报错或探针未采到状态不足以证明确认失效；单帧不能证明互动不存在。图内实测的遮挡按可读性分级。接受没有强制载体规定的正式附件，以及题面未限定形式的等效操作。标题和评价的数字不能跨标的、跨日期、跨口径比较。若独立观察与已有同日实测冲突，说明具体冲突或保留待核。
输出 JSON {"runs":{"run_id":{"issues":[{"index":0,"verdict":"caught","rubric_ids":["r10"],"reason":"…"}],"false_deductions":[{"rubric_id":"r01","reason":"…"}]}}}。
每份 run 即使为空也必须给 issues 和 false_deductions。false_deductions 仅给有正证据可反驳的真实误扣，不把题意模糊、漏采或未知判成误扣。"""


def compact_native(native):
    if not native:
        return {}
    return {k:native.get(k) for k in ("decision","matched_rules","review_reasons","gates")}


def validates(result, samples, rubric_ids):
    runs = result.get("runs", {})
    if set(runs) != set(samples):
        raise ValueError("return every requested run exactly")
    allowed = {"caught","missing_rubric","missed_judge","capture_gap","unsubstantiated"}
    for run, decision in runs.items():
        if sorted(i["index"] for i in decision["issues"]) != list(range(len(samples[run]["independent_issues"]))):
            raise ValueError("each issue index must occur once")
        if any(i["verdict"] not in allowed or not set(i["rubric_ids"]) <= rubric_ids or not i["reason"]
               for i in decision["issues"]):
            raise ValueError("invalid issue verdict, rubric ID or reason")
        if any(i["rubric_id"] not in rubric_ids or
               samples[run]["judged"].get(i["rubric_id"], {}).get("rating") not in {"partial","fail"}
               or not i["reason"] for i in decision["false_deductions"]):
            raise ValueError("false deductions must correspond to an actual scored deduction")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("batch","native","config","out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--scores", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    batch, out = args.batch, args.out
    audits = args.audit or batch / "blind_audit"
    scores = args.scores or batch / "scores"
    maps = {t["query_id"]:t for t in read_json(batch/"reward_map.json")["tasks"]}
    bundles = {t["task_id"]:t for t in read_json(batch/"rubrics.json")}
    native_records = {r["run_id"]:r for r in read_json(args.native/"summary.json")["records"]}
    client = Services.load(args.config)
    out.mkdir(parents=True, exist_ok=True)

    def compare(q):
        bundle, task = bundles[q], maps[q]
        positions = {i:key for key,i in task["gate_positions"].items()}
        positions.update({i["office_index"]:i["id"] for i in task["items"]})
        rubric = {positions[i]:row for i,row in enumerate(bundle["rubrics_optimized"])}
        records = read_json(scores/(q+".json"))["scores"]
        samples = {}
        for row in records:
            run = row["score"]["run_id"]
            audit = read_json(audits/(run+".json"))
            a = audit["result"]
            samples[run] = {"independent_issues":a["issues"],"independent_query_check":a["query"],
                            "independent_qc_check":a["quality"], "native":compact_native(native_records.get(run)),
                            "judged":{**row["judgement"]["gates"],**row["judgement"]["items"]},
                            "structured_findings":row.get("qc_audit", {}).get("confirmed_defects", [])}
        payload = {"query":bundle["query"],"query_check_names":audit["query_checks"],"rubrics":rubric,
                   "qc_mappings":task.get("qc_coverage", []),"samples":samples}
        fingerprint = sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        path = out/(q+".json")
        if path.is_file():
            prior = read_json(path)
            if prior.get("fingerprint")==fingerprint and prior.get("result"):
                return prior
        trace = {"task_id":q,"calls":[]}
        model = SimpleNamespace(models=["gemini-3.8-flash","deepseek-v4.1-flash-1017","qwen4-max"],
                                model_max=4, timeout=65, max_tokens=6400, verbose=False)
        receipt = {"task_id":q,"fingerprint":fingerprint,"calls":trace["calls"]}
        try:
            receipt["result"] = model_json(client,model,"compare",PROMPT,payload,
                                           lambda r:validates(r,samples,set(rubric)),trace)
        except ValueError as exc:
            receipt["error"] = str(exc)
        write_file(path,receipt)
        print(q,"valid" if receipt.get("result") else "retry",flush=True)
        return receipt

    with ThreadPoolExecutor(args.jobs) as pool:
        all_results = list(pool.map(compare, bundles))
    write_file(out/"summary.json",{"queries":[r["task_id"] for r in all_results if r.get("result")],
                                   "missing":[r["task_id"] for r in all_results if not r.get("result")]})
    if any(not r.get("result") for r in all_results):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
