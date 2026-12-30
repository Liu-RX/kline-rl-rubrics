"""Verify the follow-up output against the exact first-stage receipts."""
import argparse
import hashlib
import json
from pathlib import Path

from kline.scoring.score_kline import score


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def verify(args):
    spec = load(args.reward_map)
    first = {row["judgement"]["run_id"]: row["judgement"]
             for f in args.scores.glob("kline*.json") for row in load(f)["scores"]}
    checks = []
    for path in sorted(args.follow_up.glob("kline*.json")):
        result = load(path)
        run_id = result["run_id"]
        original = first[run_id]
        final = result["judgement"]
        states = result["agent_checks"]
        expected_hash = hashlib.sha256(json.dumps(original, sort_keys=True).encode()).hexdigest()
        assert result["source_judgement_sha256"] == expected_hash, run_id
        assert result["before"] == score(spec, original) and result["after"] == score(spec, final), run_id
        assert result["before"]["score_range"][0] <= result["after"]["score_range"][0], run_id
        assert result["before"]["score_range"][1] >= result["after"]["score_range"][1], run_id
        assert {k: v for k, v in original.items() if k != "items"} == {
            k: v for k, v in final.items() if k != "items"}, run_id
        verified = {x["id"] for x in states if x["status"] == "verified"}
        actual = {id for id, item in original["items"].items() if item != final["items"][id]}
        assert actual == verified <= set(result["before"]["unknown"]), run_id
        for receipt in states:
            item_id = receipt["id"]
            for snapshot in receipt["states"]:
                if digest := snapshot.get("image_sha256"):
                    image = args.follow_up / run_id / item_id / (snapshot["id"] + ".png")
                    assert hashlib.sha256(image.read_bytes()).hexdigest() == digest, str(image)
            if item_id in verified:
                assert receipt["proposal"]["rating"] == receipt["verification"]["rating"] == final["items"][item_id]["rating"]
                assert final["items"][item_id]["evidence"].startswith(f"agent:{run_id}/{item_id}/")
            checks.append({"run_id": run_id, "item_id": item_id, "status": receipt["status"],
                           "before_range": result["before"]["score_range"], "after_range": result["after"]["score_range"]})
    summary = load(args.follow_up / "summary.json")
    assert summary["agent_items"] == len(checks)
    assert summary["verified_items"] == sum(x["status"] == "verified" for x in checks)
    print(json.dumps({"verification": "passed", **summary, "item_results": checks}, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reward_map", type=Path)
    parser.add_argument("scores", type=Path)
    parser.add_argument("follow_up", type=Path)
    verify(parser.parse_args())


if __name__ == "__main__":
    main()

