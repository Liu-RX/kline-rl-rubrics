"""Retry only missing vision receipts and replay scoring with the frozen text reply."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import sys
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from kline.generation.generate_kline_rubrics_llm import Services,read_json,write_file
from kline.legacy.judge_kline_rollouts import JUDGE_VERSION,compact,score_evidence,shared_gap_reference,verified_findings
from kline.scoring.kline_qc_evidence import document_adjustment_mismatches
from kline.legacy.kline_visual_review import judge_visual_items,load_images,required_states


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("batch","dataset","evidence","config"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--jobs",type=int,default=3)
    parser.add_argument("--source",default="scores")
    parser.add_argument("--output",default="scores_recovered")
    parser.add_argument("--replay-query",action="append",default=[])
    args=parser.parse_args()
    batch=args.batch
    original=read_json(batch/args.source/"summary.json")
    spec=read_json(batch/"reward_map.json")
    bundles={b["task_id"]:b for b in read_json(batch/"rubrics.json")}
    tasks={t["query_id"]:t for t in spec["tasks"]}
    index={r["run_id"]:r for r in read_json(args.dataset/"index.json")}
    svc=Services.load(args.config)
    out=batch/args.output
    out.mkdir(exist_ok=True)

    def recover(receipt):
        q=receipt["task_id"]
        rows=receipt["scores"]
        replay=q in args.replay_query
        incomplete=rows if replay else [row for row in rows if row.get("vision_review",{}).get("status")=="unavailable"]
        if not incomplete:
            return receipt
        bundle,task=bundles[q],tasks[q]
        query,office=bundle["query"],bundle["rubrics_optimized"]
        plan=task.get("qc_coverage",[])
        text={g:{"dimension":"delivery",**office[pos]} for g,pos in task["gate_positions"].items()}
        visual={}
        for item in task["items"]:
            key=item["id"]
            target=visual if item["dimension"]=="visual" else text
            target[key]={"dimension":item["dimension"],**office[item["office_index"]]}
            attached=[c for c in plan if c["item_id"]==key]
            if attached:
                target[key]["qc_checks"]=[c["check_id"] for c in attached]
                target[key]["qc_states"]=list(dict.fromkeys(s for c in attached for s in c["states"]))
        peer=shared_gap_reference([read_json(args.evidence/(r["score"]["run_id"]+".json")) for r in rows],query)
        retries={}
        for base in incomplete:
            run=base["score"]["run_id"]
            f=args.evidence/(run+".json")
            if sha256(f.read_bytes()).hexdigest()!=receipt["evidence_sha256"][run]:
                raise ValueError(f"Evidence mismatch for retry: {run}")
            data=read_json(f)
            evidence=compact(data,query)
            workspace=(args.dataset/index[run]["path"]/"workspace").resolve()
            facts,more=verified_findings(data,workspace,q,query,peer)
            evidence["confirmed_checks"]=facts
            if peer:
                evidence["M"]["query_reference_gap_rank"]=peer
            if more:
                evidence["D"]["focused_answer_lines"]=more
            scope={r["check_id"] for r in plan}
            observations=[]
            if "cross_delivery_adjustment" in scope:
                observations.extend({"check_id":"cross_delivery_adjustment","rating":"partial",**x}
                                    for x in document_adjustment_mismatches(workspace,data["declared"],evidence["M"]["recomputed"]))
            kinds={"displayed_volume_unit":"volume_share_unit","hover_shares_without_hands":"hover",
                   "published_trading_day_count":"trading_window","adjustment_ratio_claim":"cross_delivery_adjustment",
                   "pan_slider_label_stale":"zoom_pan"}
            observations.extend({"check_id":kinds[x["kind"]],"rating":"partial",
                                 "evidence":x["evidence"],"fact_kind":x["kind"]}
                                for x in facts if kinds.get(x["kind"]) in scope)
            images=load_images(data,args.evidence)
            if replay and base.get("vision_review",{}).get("status")=="reviewed":
                audit=base["vision_review"]
                states={meta["id"]:meta["state"] for meta in audit["screenshots"]}
                items={}
                for key,entry in audit["verdicts"].items():
                    cited={states[n] for n in entry["images"]}
                    missing=[sorted(group) for group in required_states(visual[key]) if not cited.intersection(group)]
                    label="、".join(entry["images"])
                    reason=f"视觉 {label} {entry['reason']}".strip()
                    if missing:
                        reason="视觉回执缺少判据要求的截图状态："+"、".join("/".join(group) for group in missing)+"。"
                        if label:
                            reason+=" 已有截图观察："+entry["reason"]
                    items[key]={"rating":"unknown" if missing else entry["rating"],"evidence":reason}
                merged={"items":items,"audit":audit.copy()}
                final=score_evidence(base["label"],base["model_judgement"],merged,spec,text,plan,facts,evidence,
                                     observations,[m for m,_ in images[0]],query)
                final["vision_recovery_judge_version"]=JUDGE_VERSION
                retries[run]=final
                continue
            opts=SimpleNamespace(vision_model="gemini-3.8-flash",vision_attempts=2,
                                 vision_fallback_model=["qwen4-max"],timeout=55,max_tokens=5400)
            keys=list(visual)
            merged={"items":{},"audit":{"status":"reviewed","issues":images[1], "calls":[],
                                       "items":keys,"screenshots":[],"verdicts":{},"accepted":[],
                                       "insufficient_states":[],"previous_calls":base["vision_review"]["calls"]}}
            metadata={}
            for start in range(0,len(keys),2):
                batch_keys=keys[start:start+2]
                result=judge_visual_items(run,{k:visual[k] for k in batch_keys},query,evidence,images,opts,svc)
                merged["items"].update(result["items"])
                audit=result["audit"]
                for call in audit["calls"]:
                    merged["audit"]["calls"].append({**call,"rubric_ids":batch_keys})
                for shot in audit.get("screenshots",[]):
                    metadata[shot["id"]]=shot
                for key in ("accepted","insufficient_states"):
                    merged["audit"][key].extend(audit.get(key,[]))
                merged["audit"]["verdicts"].update(audit.get("verdicts",{}))
                if audit["status"]!="reviewed":
                    merged["audit"]["status"]="partial_recovery"
            merged["audit"]["screenshots"]=list(metadata.values())
            final=score_evidence(base["label"],base["model_judgement"],merged,spec,text,plan,facts,evidence,observations,
                                 [m for m,_ in images[0]],query)
            final["vision_recovery_judge_version"]=JUDGE_VERSION
            retries[run]=final
            print(run,merged["audit"]["status"],flush=True)
        return {**receipt,"scores":[retries.get(row["score"]["run_id"],row) for row in rows],
                "recovered_runs":list(retries)}

    with ThreadPoolExecutor(args.jobs) as pool:
        final=list(pool.map(recover,original["tasks"]))
    for receipt in final:
        write_file(out/(receipt["task_id"]+".json"),receipt)
    write_file(out/"summary.json",{**original,"tasks":final,"recovery_judge_version":JUDGE_VERSION})
    print("Retried",sum(len(x.get("recovered_runs",[])) for x in final),"visual receipts.")


if __name__=="__main__":
    main()
