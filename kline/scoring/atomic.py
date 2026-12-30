"""Generate task rules and run the browser judge on a local delivery manifest."""
import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from kline.generation.generate_kline_rubrics_llm import Services, object_text

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "evaluation/atomic"
MODEL = "gemini-3.8-flash"
VISUAL = [
    "常驻文字标注对主图蜡烛实体或影线的遮挡程度（无遮挡得满分）",
    "关键图表文字在默认视口的可辨读性",
    "窄屏下主图的可读性",
]
GENERATE = """仅依据题目生成中文客观验收项。输出 JSON {"rules":["..."]}。
每条仅一个不可再拆的布尔命题。并列字段、日期、指标、操作、展示位置、算法、联动结果逐一拆开。
例如悬停日期、开、高、低、收、量六条。逐日明细同理。明确具体标的、日期和公式。
只考查产物内可复核的表现和计算，不要求外部行情真值、数据来源、引用、检索、链接或溯源。
核心图表只需一条蜡烛图呈现。避免重复、主观美观、额外要求。不要编号。"""


def read(path):
    return json.loads(path.read_text("utf8"))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf8")
    tmp.replace(path)


def ask(prompt, payload, images=()):
    content, _, _ = client.chat(MODEL, prompt, payload, 120, 8000, images=images)
    return object_text(content)


def generate(query, *, ask_fn=None):
    invoke = ask_fn or ask
    rules = invoke(GENERATE, query["query"])["rules"]
    rules = invoke(GENERATE + """
逐项复审草稿并输出完整修订列表。拆分起止日期、复权方式和基准日、每种交互结果。
限定词只作用于原题所属要求，区分框选和全区间。覆盖分析意图，检查排名首日及跨窗边界，禁止擅自放宽前后天数要求。
即使题面要求标注来源或取数时间也跳过这些项。""", {"query": query["query"], "draft": rules})["rules"]
    rules = [rule for rule in rules if not re.search("来源|检索|溯源|引用|数据源|出处|取数时间|抓取时间|数据提供商", rule)]
    if not rules or len(set(rules)) != len(rules):
        raise ValueError("empty or duplicate rules")
    for rule in rules:
        if not rule.strip():
            raise ValueError(rule)
    return {"objective": rules, "subjective": VISUAL}


def process(query):
    key = query["id"]
    path = OUT / "rules" / (key + ".json")
    if path.exists() and not args.regenerate:
        return
    for attempt in range(3):
        try:
            save(path, generate(query))
            print(key, flush=True)
            return
        except Exception as exc:
            print(key, type(exc).__name__, str(exc)[:100], flush=True)
    raise RuntimeError(key)


def queries():
    return read(ROOT / "examples/debug_set.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--regenerate", action="store_true", help="replace frozen rules with fresh model output")
    parser.add_argument("--config", type=Path, default=ROOT.parent / "1214_model_api_config")
    args = parser.parse_args()
    client = Services.load(args.config)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(process, queries()))
