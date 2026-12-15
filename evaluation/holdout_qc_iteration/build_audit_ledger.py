"""Join source-bound evidence, both audit lanes, and all final decisions by rollout."""
from collections import Counter
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def score_directory(batch):
    return next((name for name in ("scores_verified","scores_recovered") if (batch/name/"summary.json").is_file()),"scores")


def indexed_scores(batch):
    result={}
    summary=read(batch/score_directory(batch)/"summary.json")
    if summary["failures"]:
        raise ValueError(f"Incomplete production scoring in {batch.name}")
    for receipt in summary["tasks"]:
        for row in receipt["scores"]:
            run=row["score"]["run_id"]
            if run in result:
                raise ValueError(f"Duplicate run {run}")
            result[run]=row
    return result


def audited_run(batch, run, q):
    audit=read(batch/"blind_audit"/(run+".json"))
    comparison=read(batch/"comparison"/(q+".json"))["result"]["runs"][run]
    actual=audit["result"]
    candidates=actual["issues"]
    assert sorted(x["index"] for x in comparison["issues"])==list(range(len(candidates)))
    issues=[{**candidates[x["index"]], **x} for x in comparison["issues"]]
    return {"query_audit":actual["query"], "query_check_names":audit["query_checks"],
            "quality_audit":actual["quality"],"disposition_of_issues":issues,
            "false_deductions":comparison["false_deductions"],
            "evidence_screenshots":[{"id":s["id"],"state":s["state"]} for s in audit["screenshots"]]}


def main():
    split=read(HERE/"split.json")
    root=HERE/"baseline"
    final=HERE/"release_held_out"
    dev=HERE/"release_dev"
    original_dev=HERE/"release_original_dev"
    before,held,promoted,controls=(indexed_scores(x) for x in (root,final,dev,original_dev))
    assert (len(before),len(held),len(promoted),len(controls))==(45,25,20,45)
    assert set(held).isdisjoint(promoted) and set(held)|set(promoted)==set(before)
    assert set(controls).isdisjoint(before)
    override={}
    for directory,run in (("release_supplement","kline_04__r03"),("release_navigator_verified","kline_extra_K08__r02")):
        batch=HERE/directory
        if (batch/"scores"/"summary.json").is_file():
            supplement=indexed_scores(batch).get(run)
            if supplement is not None:
                promoted[run]=supplement
                override[run]=batch
    ledger={}
    for run,first in sorted(before.items()):
        q=first["score"]["query_id"]
        final_path=final if run in held else override.get(run,dev)
        base_scores=score_directory(final_path)
        end=held.get(run) or promoted[run]
        native=read(root/"native_review"/(run+".json"))
        native_flags=[{"rule":native["payload"]["flags"][key],"result":item}
                      for key,item in native.get("result",{}).get("flags",{}).items()]
        row={"query_id":q,"cohort":"retained_comparison" if run in held else "promoted_development",
             "baseline_score":first["score"],"baseline_two_lane_audit":audited_run(root,run,q),
             "native":{"decision":native["native"]["decision"],"rules":native_flags,
                       "review_reasons":native["native"]["review_reasons"],"manual_note":native.get("visual_note"),
                       "record":str(Path("baseline/native_review")/(run+".json"))},
             "release_score":end["score"],"release_confirmed_defects":end["qc_audit"]["confirmed_defects"],
             "release_receipt":str(Path(final_path.name)/base_scores/(q+".json"))}
        if run in held:
            row["release_two_lane_audit"]=audited_run(final,run,q)
        ledger[run]=row

    def issue_counts(path):
        return dict(Counter(issue["verdict"] for row in ledger.values()
                            for issue in row.get(path,{}).get("disposition_of_issues",[])))

    def counts(scores):
        return {"rollouts":len(scores),"determinate":sum(x["score"]["status"]=="scored" for x in scores.values()),
                "pending":sum(x["score"]["status"]=="pending" for x in scores.values()),
                "pending_items":sum(len(x["score"]["unknown"]) for x in scores.values())}

    result={"baseline":counts(before),"original_dev":counts(controls),"promoted":counts(promoted),
            "retained":counts(held), "baseline_issue_disposition":issue_counts("baseline_two_lane_audit"),
            "release_held_out_issue_disposition":issue_counts("release_two_lane_audit"),"rollouts":ledger}
    (HERE/"artifact_audit_ledger.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="rollouts"},ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
