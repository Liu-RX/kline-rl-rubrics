"""Compare legacy requirements with frozen atomic rules and group equivalent fields."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
import kline.scoring.atomic as atomic
from kline.scoring.atomic import ROOT, OUT, ask, save, read, queries, Services
from kline.legacy.screen_local import BASE

COMPARE = """你是K线RL验收标准编辑。根据题面、旧版标准和原子版逐项对照，生成适度合并后的客观标准。
输出JSON {"groups":[["一条中文验收标准",[原子版整数编号,...]],...],"audit":[["r01","保留/补回/排除/部分","具体说明原子版遗漏了什么或对应关系",[合并后groups编号从1起]],...]}。
必须将所有原子编号从1开始恰好各用一次。尽量保留原文的具体要求。合并同一控件悬停日期及OHLCV等字段为一条、同一留存明细的日期及OHLCV字段为一条，明确列字段；标的和日期窗口可合并。不同操作、算法、分析目的各自独立。不要打包不相关的条件。
逐条覆盖旧版，缺失的可验证条件加入groups，对应原子编号可为[]。尤其检查观察窗中间缺口、预热混入、复权基准一致性、附件与主图一致、数值精度、极值日期定位、切换联动、选区重算、均线预热和方向、表格着色。只采用适用项，避免重复。旧版锚点是验收方法，不把取证次数当产品需求。
完全排除数据来源、检索、外部行情真值、公司行动证据、取数时点。保留产品内部口径检查。禁止凭空设定展示或披露要求。
另有固定主观项评判文字遮挡蜡烛、关键文字可读性、窄屏、交互后可读性。无需重复生成这些主观项。主图实际绘制、操作确实生效属于客观项。
audit按旧编号逐一列出，状态字段四选一：保留=原子版已涵盖，补回=原子版缺失且本版补足，排除=仅外部查验，部分=可验部分保留。纯主观或排除项映射可为空。"""
VISUAL = atomic.VISUAL + ["操作后浮窗或动态标注的可读性（检查出界与文字互相遮盖）"]


def generate(query):
    key = query["id"]
    path = BASE/"rules"/(key+".json")
    if path.exists():
        return
    source = read(OUT/"rules"/(key+".json"))["objective"]
    old = legacy[key]
    payload = {"query":query["query"], "old":old, "atomic":dict(enumerate(source,1))}
    for attempt in range(4):
        try:
            result = ask(COMPARE,payload)
            groups = result["groups"]
            if sorted(i for _,indices in groups for i in indices) != list(range(1,len(source)+1)):
                raise ValueError("原子编号必须全部分配一次")
            if [a[0] for a in result["audit"]] != list(old):
                raise ValueError("旧版编号必须保留完整")
            for _,status,reason,indices in result["audit"]:
                if status not in ("保留","补回","排除","部分") or not reason or any(i<1 or i>len(groups) for i in indices):
                    raise ValueError("旧项状态或映射无效")
            for rule,_ in groups:
                if re.search("来源|检索|溯源|数据源|出处|取数时间",rule):
                    raise ValueError("移除来源类标准")
            save(path,dict(groups=groups,audit=result["audit"],old=old,atomic=source,subjective=VISUAL))
            print(key,len(groups),flush=True)
            return
        except (ValueError,KeyError,OSError,TypeError) as exc:
            print(key,str(exc)[:80],flush=True)
            payload["feedback"]=str(exc)[:120]
    raise RuntimeError(key)


if __name__ == "__main__":
    atomic.client = Services.load(ROOT.parent/"1214_model_api_config")
    dashboard = ROOT/"evaluation/harness_follow_up/dashboard/data.js"
    data = json.loads(dashboard.read_text("utf8").split("=",1)[1].strip().rstrip(";"))
    legacy = {q["id"]:{r["id"]:r["item"] for r in q["rubrics"]} for q in data["queries"]}
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(generate,queries()))
