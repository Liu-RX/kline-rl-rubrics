"""Check the confirmed promoted defects and positive controls against release receipts."""
from pathlib import Path
import json

HERE=Path(__file__).resolve().parent
BATCH=HERE/"release_dev"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    summary=read(BATCH/"scores"/"summary.json")
    rows={row["score"]["run_id"]:row for task in summary["tasks"] for row in task["scores"]}
    if len(rows)!=20 or summary["failures"]:
        raise ValueError("The 20 promoted products need complete score receipts.")

    def screens(run):
        return [s for chart in read(BATCH/"evidence"/(run+".json"))["html"].values()
                for s in chart.get("visual_screens",[])]

    def has(run,check,*words):
        return any(hit["check_id"]==check and all(word in hit["evidence"] for word in words)
                   and hit["rating_applied"] in {"partial","fail","blocked_by_root"}
                   for hit in rows[run]["qc_audit"]["confirmed_defects"])

    def reason(run,*words):
        return any(all(word in i["evidence"] for word in words)
                   for i in rows[run]["judgement"]["items"].values()
                   if i["rating"] in {"pass","partial","fail"})

    tests={
        "NVDA four interactive products have actual images for both pricing states":all(
            {"quote_raw","quote_adjusted"} <= {s["state"] for s in screens("kline_04__"+n)}
            for n in ("r01","r02","r03","r05")),
        "NVDA r01 malformed export independently retained":reason("kline_04__r01","列数不符"),
        "NVDA r05 arbitrary dates actually selected":all(
            any(len(chart.get("quote_lookup",[]))>=2 for chart in
                read(BATCH/"evidence"/("kline_04__"+n+".json"))["html"].values())
            for n in ("r01","r05")),
        "NVDA cold chart still scores zero":rows["kline_04__r04"]["score"]["score_range"]==[0,0],
        "K08 price adjustment statement evidenced":has("kline_extra_K08__r01","cross_delivery_adjustment","0.920518","0.920502"),
        "K08 prior incorrect raw MA comparison guarded by verified peer anchor":(
            "601216.SH" in read(BATCH/"evidence"/"kline_extra_K08__r01.json")["market"].get("peer_anchor_references",{})
            and not any("5.455" in i["evidence"] and i["rating"] in {"partial","fail"}
                        for i in rows["kline_extra_K08__r01"]["judgement"]["items"].values())),
        "K08 hand-count tooltip observation held against hover criterion":has("kline_extra_K08__r02","hover","只显示股数","手数"),
        "K08 price-volume viewport slider and crosshair evidence consumed":reason("kline_extra_K08__r04","底部滑块","贯通"),
        "K08 summary cards collision is scored":has("kline_extra_K08__r05","axis_overlays","21,800,336.35","114.82"),
        "K09 trading days info corrected in score":has("kline_extra_K09__r03","trading_window","27 个","28 条"),
        "MSFT month-day date labels overlap actually scores":has("kline_02__r01","axis_overlays","04-30","2026-05-01"),
        "MSFT date return auxiliary chart gauge genuinely clipped and judged":has("kline_02__r04","axis_overlays","auxiliary","6.7%"),
    }
    metrics={"tests":tests,"passed":sum(tests.values()),"expected":len(tests),"production_failures":summary["failures"],
             "release_versions":sorted({task["judge_version"] for task in summary["tasks"]})}
    (BATCH/"acceptance.json").write_text(json.dumps(metrics,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(metrics,ensure_ascii=False,indent=2))
    if not all(tests.values()):
        raise SystemExit(2)


if __name__=="__main__":
    main()
