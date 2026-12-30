"""Publish objective QC changes with immutable three-level visual verdicts."""
from collections import Counter
from statistics import mean
from urllib.parse import unquote
import hashlib
import json

from kline.scoring.atomic import ROOT,read,save
from kline.legacy.qc_replay import AUDIT,PREVIOUS,DATA,EVIDENCE
from kline.legacy.visual_three import dataset
from kline.legacy.judge_atomic import validate

HERE=AUDIT/"dashboard"


def link(path):
    return "../../qc_audit/"+path.relative_to(AUDIT).as_posix()


def publish():
    queries,library=dataset()
    totals=Counter()
    for q in queries:
        key=q["id"]
        spec=read(AUDIT/"spec"/(key+".json"))
        rules=spec["rules"]
        q.update(rules=rules,changes=spec["changes"],checks=spec["checks"])
        save(AUDIT/"published"/(key+".json"),spec)
        for r in q["runs"]:
            tid=r["run_id"]
            name=tid+".json"
            old=read(PREVIOUS/name)
            prior=old["rules"]["objective"]
            before=old["rows"][:len(prior)]
            visual=old["rows"][len(prior):]
            assert rules["subjective"]==old["rules"]["subjective"]
            replay=read(AUDIT/"decisions"/name)
            proof=read(AUDIT/"proof"/name)
            QC=read(AUDIT/"screen/results/items"/name)
            assert QC["corrected"]["decision"]==r["screen"]["decision"]
            assert set(spec["changes"])<=replay["rows"].keys()
            workspace=DATA/"tasks"/tid/"workspace"
            inputs=read(ROOT/"evaluation/atomic/release"/tid/"result.json")["inputs"]
            assert all(hashlib.sha256((workspace/file).read_bytes()).hexdigest()==digest
                       for file,digest in inputs["files"].items())
            assert read(EVIDENCE/name)["html"][r["pages"][0]]["sha256"]==inputs["files"][r["pages"][0]]
            objective=before+[None]*(len(rules["objective"])-len(prior))
            updates=[]
            for i,(score,reason) in replay["rows"].items():
                index=int(i)-1
                original=objective[index]
                facts=proof["findings"].get(i,[])
                if facts and score!=0:
                    raise ValueError((tid,i,"review contradictory evidence",reason))
                if facts:
                    reason=" ".join(dict.fromkeys(f["evidence"] for f in facts))
                objective[index]=[score,reason]
                if score==0 and (original is None or original[0]!=0):
                    category="新增规则" if original is None else ("补充验收条件" if i in spec["changes"] else "原规则漏判")
                    updates.append(dict(index=index,category=category,previous=original,reason=reason))
                    totals[category]+=1
            rows=objective+visual
            score=validate(rows,rules)
            totals["products"]+=1
            totals["affected"]+=bool(updates)
            totals["before"]+=sum(v==0 for v,_ in before)
            totals["after"]+=sum(v==0 for v,_ in objective)
            totals["objective"]+=len(objective)
            totals["reviewed"]+=len(replay["rows"])
            totals["flags"]+=len(replay["flags"])
            receipt=AUDIT/"published"/name
            save(receipt,dict(rules=rules,rows=rows,score=score,before=old["score"],model=replay["model"],
                              updates=updates,reviewed=list(replay["rows"]),flags=replay["flags"]))
            r.update(rows=rows,score=score,before=old["score"],receipt=link(receipt),
                     audit=dict(updates=updates,proof=link(AUDIT/"proof"/name),flags=replay["flags"],
                                reviewed=list(replay["rows"]),reference=bool(proof["M"]["recomputed"])))
            r["screen"]["report"]=link(AUDIT/"screen/results/items"/name)
            for label,url in r["shots"].items():
                if url.startswith("../") and not url.startswith("../../"):
                    r["shots"][label]="../../combined/"+url[3:]
            for label in proof["navigation"]:
                r["shots"][label]=link(AUDIT/"navigation"/tid/(label+".png"))
            for url in [*r["shots"].values(),*r["links"],r["receipt"],r["audit"]["proof"]]:
                assert (HERE/unquote(url)).is_file(),url
    totals["mean"]=mean(r["score"] for q in queries for r in q["runs"])
    save(AUDIT/"summary.json",totals)
    print(totals)
    template=(ROOT/"evaluation/combined/dashboard/index.html").read_text("utf8")
    template=template.replace("覆盖复核","客观质检").replace("合并版评测","客观质检回归")
    template=template.replace("规则变化","客观复核").replace('data-group="visual" aria-pressed="false">遮挡',
        'data-group="changed" aria-pressed="false">新扣分')
    script="window.ATOMIC = "+json.dumps(queries,ensure_ascii=False)+";\nwindow.SCREENING = "+library
    (HERE/"data.js").write_text(script+"\nwindow.QC = "+json.dumps(totals)+";","utf8")
    (HERE/"index.html").write_text(template,"utf8")


if __name__=="__main__":
    HERE.mkdir(parents=True,exist_ok=True)
    publish()
