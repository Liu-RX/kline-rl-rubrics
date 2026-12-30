"""Verify native K-line rule triggers from their exact recorded screenshots."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from kline.generation.generate_kline_rubrics_llm import Services, model_json, read_json, write_file

PROMPT = """复核原生 K 线检查触发点。原生结果是候选线索，只有画面或原生证据能定位到可见字/图形及状态才确认。
对于每个 N 编号，返回 [状态, 严重度, 理由]。状态 c=截图确认实际缺陷；a=同状态截图可反证这是几何误报，例如多行行框和嵌套 HTML 文本重复或自然出窗；u=必要动作、图层或状态截图缺证。
严重度 local/material/blocker/none，只有 c 有严重度。双视口文字相交阈值是硬筛选规则，实际 RL 缺陷另判轻微裁切、必要文字不可读等。不要照抄候选框坐标作为文字不可读的证据。不要把执行器 unsupported 或 DOM 文字位于截图外当作交付失败。
若只匹配到另一个缺陷或另一状态，保持 u 并说明。理由一定给可见的文字或位置与截图 ID；无对应截图就直接说明证据缺口。
只返回 {"flags":{"N01":["c","local","S1 看得见…"]}}。要求覆盖所有 N。"""


def viewpoints(raw, directory):
    candidates=[]
    for viewport in raw.get("viewports",[]):
        for kind in ("after_scroll","initial","zoom","resize"):
            if file:=viewport.get("shots",{}).get(kind):
                p=directory / file
                data=p.read_bytes()
                if sha256(data).hexdigest()==raw["screenshot_sha256"].get(file):
                    candidates.append((viewport["name"],kind,data,str(p.name)))
    selected=[]
    remaining=5*1024*1024
    for viewport,kind,data,file in sorted(candidates,key=lambda r: (r[1] not in {"initial","after_scroll"},r[0],r[1])):
        if len(selected)<7 and len(data)<=remaining:
            selected.append(({"id":f"S{len(selected)+1}","viewport":viewport,"state":kind,"file":file}, data))
            remaining-=len(data)
    return selected


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for n in ("native","out","config"):
        parser.add_argument(n,type=Path)
    parser.add_argument("--jobs",type=int,default=6)
    args=parser.parse_args()
    records=read_json(args.native/"summary.json")["records"]
    args.out.mkdir(parents=True,exist_ok=True)
    svc=Services.load(args.config)

    def review(index):
        run=index["run_id"]
        output=args.out/(run+".json")
        if output.is_file() and "result" in (old:=read_json(output)):
            return old
        trace={"task_id":run,"calls":[]}
        doc={"run_id":run,"native":index,"calls":trace["calls"]}
        rules={f"N{i:02d}":x for i,x in enumerate(index["matched_rules"],1)}
        if not rules:
            doc["result"]={"flags":{}}
            write_file(output,doc)
            return doc
        native=read_json(args.native/"items"/(run+".json"))
        directory=args.native/"capture"/run
        raw=read_json(directory/"raw.json")
        selected=viewpoints(raw,directory)
        options=SimpleNamespace(models=["gemini-3.8-flash","deepseek-v4.1-flash-1017","qwen4-max"],model_max=3,
                                timeout=36,max_tokens=3000,verbose=False,images=[(m["id"],png) for m,png in selected])
        payload={"flags":rules,"available_screens":[m for m,_ in selected],"rule_evidence":native["corrected"].get("evidence",[]),
                 "review_reasons":index["review_reasons"],"state_geometry":native["proof"].get("geometry_states",[])}
        doc["payload"]=payload

        def validate(x):
            flags=x.get("flags",{})
            if set(flags)!=set(rules):
                raise ValueError(f"expected flags {', '.join(rules)}")
            for state,severity,note in flags.values():
                if (state not in {"c","a","u"} or not note or
                    (state=="c" and severity not in {"local","material","blocker"}) or
                    (state!="c" and severity!="none")):
                    raise ValueError("use valid status, severity and evidence reason")
        try:
            doc["result"]=model_json(svc,options,"native_review",PROMPT,payload,validate,trace)
        except (TypeError,ValueError) as exc:
            doc["error"]=str(exc)
        write_file(output,doc)
        print(run,"valid" if "result" in doc else "retry",flush=True)
        return doc

    with ThreadPoolExecutor(args.jobs) as pool:
        verified=list(pool.map(review,records))
    write_file(args.out/"summary.json",{"expected":len(records),"valid":sum("result" in r for r in verified),
                                       "missing":[r["run_id"] for r in verified if "result" not in r]})
    if any("result" not in r for r in verified):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
