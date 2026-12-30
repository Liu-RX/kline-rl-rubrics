"""Aggregate adjudicated item ratings into an RL reward."""
import argparse
import json
from pathlib import Path


IMPACT_DIMENSIONS = {
    "verified_fake_or_material_market_error": {"market", "evidence"},
    "material_core_calculation_error_or_absence": {"result"},
    "broken_required_key_operation": {"interaction"},
}


def validate_ratings(records, expected, allowed, label):
    if not isinstance(records, dict) or records.keys() != expected:
        raise ValueError(f"{label}: expected IDs {', '.join(sorted(expected))}")
    for key, record in records.items():
        rating = record.get("rating") if isinstance(record, dict) else None
        if not isinstance(rating, str) or rating not in allowed:
            raise ValueError(f"{key}: invalid or missing rating")
        evidence = record.get("evidence")
        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError(f"{key}: evidence is required")


def score(spec, judgement):
    if not isinstance(judgement, dict):
        raise ValueError("judgement must be a JSON object")
    query_id = judgement.get("query_id")
    task = next((t for t in spec["tasks"] if t["query_id"] == query_id), None)
    if task is None:
        raise ValueError(f"unknown query_id: {query_id}")

    rubric_hash = judgement.get("rubrics_sha256")
    if rubric_hash is not None and rubric_hash != task.get("rubrics_sha256"):
        raise ValueError("judgement was produced for a different rubric")

    gates = judgement.get("gates", {})
    validate_ratings(gates, set(task["required_floor"]), {"pass", "fail", "unknown"}, "gates")
    response = {
        "query_id": query_id,
        "run_id": judgement.get("run_id"),
        "rubric_version": spec["rubric_version"],
    }
    if any(record["rating"] == "fail" for record in gates.values()):
        return {
            **response,
            "status": "scored",
            "score_range": [0, 0],
            "reward": 0,
            "caps": ["no_usable_primary_chart"],
            "unknown": [],
        }

    items = {item["id"]: item for item in task["items"]}
    records = judgement.get("items", {})
    validate_ratings(records, items.keys(), spec["ratings"], "items")
    pending_gates = [key for key, value in gates.items() if value["rating"] == "unknown"]
    pending_items = []
    triggered = set()
    totals = {dimension: [0, 0, 0] for dimension in spec["dimensions"]}
    for key, record in records.items():
        item = items[key]
        rating = record["rating"]
        impact = record.get("impact")
        root = record.get("root")
        if root is not None and rating != "blocked_by_root":
            raise ValueError(f"{key}: root is only available on blocked_by_root")
        if impact is not None:
            dimensions = IMPACT_DIMENSIONS.get(impact, set()) if isinstance(impact, str) else set()
            if rating != "fail" or item["dimension"] not in dimensions:
                raise ValueError(f"{key}: impact is incompatible with the rating or dimension")
            triggered.add(impact)
        if rating == "blocked_by_root":
            if not isinstance(root, str) or root not in records or records[root]["rating"] not in {"partial", "fail"}:
                raise ValueError(f"{key}: root must reference a partial or failed item")
            continue

        low, high, total = totals[item["dimension"]]
        weight = item["weight"]
        if rating == "unknown":
            pending_items.append(key)
            high += weight
        else:
            points = weight * spec["ratings"][rating]
            low += points
            high += points
        totals[item["dimension"]] = [low, high, total + weight]

    def weighted_score(index):
        active = [
            (totals[dimension], weight)
            for dimension, weight in spec["dimensions"].items()
            if totals[dimension][2] > 0
        ]
        return 100 * sum(t[index] / t[2] * weight for t, weight in active) / sum(
            weight for _, weight in active
        )

    cap = min((spec["caps"][impact] for impact in triggered), default=100)
    lower = 0 if pending_gates else min(cap, weighted_score(0))
    upper = min(cap, weighted_score(1))
    pending = sorted(pending_gates + pending_items)
    return {
        **response,
        "status": "pending" if pending else "scored",
        "score_range": [round(lower, 4), round(upper, 4)],
        "reward": None if pending else round(lower / 100, 6),
        "caps": sorted(triggered),
        "unknown": pending,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("judgement", type=Path)
    parser.add_argument(
        "--rubrics", type=Path, default=Path(__file__).resolve().parents[2]/"examples/kline_rl_reward_map.json",
        help="reward mapping emitted with generate_kline_rubrics.py --reward-map"
    )
    args = parser.parse_args()
    try:
        spec = json.loads(args.rubrics.read_text(encoding="utf-8-sig"))
        judgement = json.loads(args.judgement.read_text(encoding="utf-8-sig"))
        result = score(spec, judgement)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"error: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
