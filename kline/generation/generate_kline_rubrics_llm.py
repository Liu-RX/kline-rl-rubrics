"""Three-stage LLM generation of office-format experience rubrics."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from kline.generation.generate_kline_rubrics import CAPS, DIMENSIONS, RATINGS, digest, write_file


ROOT = Path(__file__).resolve().parents[2]
VERSION = "4.17-holdout-qc"
MONTHLY_VIEW = r"月度视图|月份视图|按月(?:份)?(?:切换|视图)|切换月份|月度切换|单月(?:图表|视图)|月度图"
PRICE_EXPORT = r"(?:可导出|导出).{0,18}(?:逐日|明细).{0,10}(?:同步|切换)|切换后.{0,36}(?:导出|下载).{0,18}(?:逐日|明细)"

from kline.generation.kline_qc_coverage import applicable_checks, bind_coverage


def chart_symbols(query):
    tokens=re.findall(r"(?<![A-Za-z0-9])([A-Z]{1,6}(?:\.[A-Z]{1,3})?)\s*(?=[（(][\u4e00-\u9fff])|[（(]\s*([A-Z]{1,6}(?:\.[A-Z]{1,3})?)\s*[）)]",query)
    return list(dict.fromkeys(a or b for a,b in tokens if (a or b) not in {"OHLC","OHLCV","HTML","CSV","USD"}))
MAX_SEARCH_LENGTH = 200


def fail_if(condition, message):
    if condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def object_text(content):
    if not isinstance(content, str) or not content.strip():
        raise ValueError("empty model response")
    content = re.sub(r"^\s*\x60{3}(?:json)?\s*|\s*\x60{3}\s*$", "", content.strip(), flags=re.I)
    try:
        result = json.loads(content)
    except json.JSONDecodeError as error:
        blocks=re.findall(r"\x60{3}(?:json)?\s*(\{[\s\S]*?\})\s*(?:\x60{3}|$)",content,re.I)
        if len(blocks)==1:
            result=json.loads(blocks[0])
        elif not blocks and error.msg=="Extra data":
            result,end=json.JSONDecoder().raw_decode(content)
            tail=content[end:].lstrip()
            if tail.startswith(("{","[")):
                raise
        else:
            raise
    fail_if(not isinstance(result, dict), "expected an object")
    return result


def string(value):
    return isinstance(value, str) and bool(value.strip())


def string_ids(values, allowed):
    return (
        isinstance(values, list)
        and all(isinstance(value, str) and value in allowed for value in values)
        and len(values) == len(set(values))
    )


@dataclass(frozen=True)
class Services:
    model_base: str
    model_key: str
    serper_base: str
    serper_key: str

    @classmethod
    def load(cls, path):
        lines = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]

        def section(label):
            row = next((i for i, line in enumerate(lines) if label.search(line)), -1)
            if row < 0 or row + 1 >= len(lines):
                raise ValueError("missing API section")
            base = re.search(r"https?://[^\s]+", lines[row])
            if not base or not lines[row + 1].startswith("sk-"):
                raise ValueError("invalid API configuration")
            return base[0].rstrip("/"), lines[row + 1]

        try:
            model = section(re.compile(r"绿区|^model\b", re.I))
        except ValueError:
            # The compact gateway config contains one endpoint and credential, with no section headers.
            endpoints = re.findall(r'https?://[^\s"\'<>]+', "\n".join(lines))
            credentials = re.findall(r"\bsk-[A-Za-z0-9_.~-]{8,}", "\n".join(lines))
            if len(lines) != 2 or len(endpoints) != 1 or len(credentials) != 1:
                raise ValueError("missing or invalid model API section") from None
            model = endpoints[0].rstrip("/"), credentials[0]
        # When enabled, retrieve Serper independently without affecting other calls.
        try:
            serper = section(re.compile(r"^serper\b", re.I))
        except ValueError:
            serper = "", ""
        return cls(*model, *serper)

    @staticmethod
    def open_request(url, key, body, timeout, proxy=None):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler(proxy or {}))
        request = urllib.request.Request(
            url, json.dumps(body, ensure_ascii=False).encode(), {"Content-Type": "application/json"}
        )
        request.add_unredirected_header("Authorization", f"Bearer {key}")
        return opener.open(request, timeout=timeout)

    def chat(self, model, system, payload, timeout, max_tokens, *, images=()):
        base = self.model_base
        endpoint = base if base.endswith("/chat/completions") else (
            base + "/chat/completions" if base.endswith(("/v1", "/openai")) else base + "/v1/chat/completions"
        )
        stream = model.startswith("deepseek") and os.environ.get("KLINE_MODEL_STREAM", "0")=="1"
        content = json.dumps(payload, ensure_ascii=False)
        if images:
            content = [{"type": "text", "text": content}]
            for image_id, png in images:
                encoded = base64.b64encode(png).decode("ascii")
                content.extend([
                    {"type": "text", "text": image_id},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
                ])
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
            "temperature": 0,
            "max_tokens": max_tokens,
            "stream": stream,
        }
        if model.startswith("deepseek"):
            body["thinking"]={"type": "disabled"}
        if stream:
            body["stream_options"]={"include_usage": True}
        started = time.monotonic()
        with self.open_request(endpoint, self.model_key, body, timeout) as response:
            if "event-stream" in response.headers.get("Content-Type", ""):
                chunks = []
                usage = {}
                resolved = model
                for line in response:
                    if time.monotonic() - started > 2 * timeout:
                        raise TimeoutError("stream duration exceeded")
                    if not line.startswith(b"data:"):
                        continue
                    event = line[5:].strip()
                    if event == b"[DONE]":
                        break
                    frame = json.loads(event)
                    if frame.get("error"):
                        raise ValueError("provider stream error")
                    usage = frame.get("usage") or usage
                    resolved = frame.get("model") or resolved
                    for choice in frame.get("choices") or []:
                        if text := choice.get("delta", {}).get("content"):
                            chunks.append(text)
                return "".join(chunks), usage, resolved
            resp = json.load(response)
        choice = resp.get("choices", [{}])[0]
        return choice.get("message", {}).get("content"), resp.get("usage", {}), resp.get("model", model)

    def search(self, query, timeout):
        if not self.serper_base:
            raise ValueError("Serper configuration unavailable")
        base = self.serper_base
        if base.endswith("/search"):
            endpoint = base
        elif base.endswith("/serper"):
            endpoint = base + "/search"
        else:
            endpoint = base + "/serper/search"
        proxy = os.environ.get("WCX_PROXY")
        with self.open_request(endpoint, self.serper_key, {"q": query, "num": 5}, timeout,
                               {"https": proxy} if proxy else urllib.request.getproxies()) as response:
            return json.load(response)


def API_error(error):
    """Return only diagnostic classes/statuses, never response payloads or credentials."""
    if isinstance(error, urllib.error.HTTPError):
        return f"HTTP {error.code}"
    if isinstance(error, (TimeoutError, urllib.error.URLError)):
        return type(error).__name__
    if isinstance(error, (ValueError, KeyError)):
        return str(error)[:240]
    return type(error).__name__


def model_json(client, args, stage, prompt, payload, check, trace, reserve=0, optional=False):
    error = ""
    budget = max(0, args.model_max - len(trace["calls"]) - reserve)
    working = next((c["model"] for c in reversed(trace["calls"]) if c.get("status")=="ok"), None)
    models = list(dict.fromkeys(([working] if working else []) + args.models))
    prior_in_stage = sum(row["stage"]==stage for row in trace["calls"])
    for attempt in range(budget):
        model = models[attempt % len(models)]
        started = time.perf_counter()
        row = {"stage": stage, "attempt": prior_in_stage + attempt + 1, "model": model}
        trace["calls"].append(row)
        current = dict(payload)
        if error:
            current["correct_previous_issue"] = error
        try:
            images = getattr(args, "images", ())
            request_options = {"images": images} if images else {}
            content, usage, model_used = client.chat(model, prompt, current, args.timeout, args.max_tokens, **request_options)
            row.update(usage=usage, response_model=model_used)
            result = getattr(args,"parse_response",object_text)(content)
            check(result)
            row["status"] = "ok"
            return result
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            error = API_error(exc)
            row.update(status="failed", error=error)
            if optional and error in {"HTTP 401", "HTTP 403", "TimeoutError", "URLError"}:
                break
        finally:
            row["seconds"] = round(time.perf_counter() - started, 3)
            if getattr(args, "verbose", False):
                print(trace["task_id"], stage, attempt + 1, row["status"], row["seconds"],
                      row.get("error", ""), file=sys.stderr, flush=True)
    raise ValueError(f"{stage} ended without a valid result ({error})")


def verify_no_contextual_opinion(query, text):
    """A narrated request from a third party does not mandate a market opinion."""
    technical_opinion = re.search(r"(?:形态|走势特征).{0,12}(?:结论|判断|分析|解读|点评)|"
                                  r"(?:给出|判断|分析|归纳|解释|总结).{0,10}(?:形态|走势特征)", text)
    if not technical_opinion:
        return
    substantive = re.search(r"(?:请|帮我|给我|我想|我要|需要|要求|务必|还要)[^。！？；\n]{0,15}"
                            r"(?:判断|分析|归纳|解释|总结|点评|识别|说明)[^。！？；\n]{0,12}(?:形态|走势特征)",query)
    fail_if(not substantive,
            "contextual descriptions and other people's questions do not require a technical pattern assessment; "
            "remove the standalone opinion requirement and cover the actual requested data, charts and computations")


def has_cleaning_request(query):
    return re.search(r"清洗|异常|重复|冲突|剔除|隔离|停牌|零成交|去重", query)


def verify_cleaning_scope(query, text):
    cleaning_requested = has_cleaning_request(query)
    added_policy = re.search(r"清洗前后|清洗后(?:可用|有效)|清洗规则|异常行(?:数|统计|并集)|同日(?:冲突|重复)|重复(?:物理)?行", text)
    fail_if(added_policy and not cleaning_requested,
            "remove the extra cleaning or duplicate-row policy; query does not ask for it")


def scope_criteria(query, draft):
    disclosure_only=not has_cleaning_request(query)
    criteria=[]
    for criterion in draft["criteria"]:
        item=criterion["item"]
        if (disclosure_only and criterion["dimension"] in {"evidence","market"} and "缺失" in item
                and re.search(r"异常清洗|冲突清洗|重复清洗",item)):
            criterion={**criterion,"item":"对确有缺失的题设行情或来源信息给出可核查的说明。",
                "anchors":"结合实际交易日和所用来源识别缺失及影响。存在缺口时核对产物是否如实标明及如何处理；完整可核实的取数无需另外出具缺失声明。"}
        if "清洗前" in query and "机械对照" in query and re.search(r"清洗影响|剔除前后|清洗前后",item) and re.search(r"极值|最高|最低",item):
            criterion={**criterion,"item":"列异常行数量、清洗前后记录数及最高最低价的变化，区分原始机械对照与清洗后有效行情。",
                "anchors":"按题设真实交易日期冻结候选窗口，区分物理行、可解析观测与有效记录。清洗前从同源原表可解析值计算，可包含其后被隔离的值。清洗后仅用最终有效集。按规则交集统计实际异常行，说明不可机械比较处。"}
        if criterion["dimension"]=="interaction" and re.search(r"前后各(?:五|5)个交易日",query) and re.search(r"点开|点击|展开",item) and "跳空" in item:
            criterion={**criterion,"anchors":"实点各跳空标记，核对事件日及之前和之后各五个相邻真实交易日。上下文可以跨出主图区间。区别事件标错、交互未打开以及打开但局部少一天。实际数据不可得按题面核对说明。"}
        if "周线" in query and "聚合" in query and criterion["dimension"] in {"market","result"} and re.search(
            r"周线聚合|周线.{0,10}(?:OHLCV|开高低收)|周[线K].{0,20}聚合|(?:交易周|自然周).{0,8}聚合",item
        ):
            criterion={**criterion,"dimension":"result","anchors":criterion["anchors"]+
                       " 判断首尾周是否截断须查看实际纳入的交易日。不把自然周的显示标签当作实际纳入的日期，也不把整个休市周补成行情。"}
        if "周线" in query and "聚合" in query and criterion["dimension"]=="interaction" and re.search(r"日线.*周线|日周|周线切换",item):
            criterion={**criterion,"item":"可在日线与周线间切换，主图呈现与所选频率相符的时间粒度。",
                "anchors":"实际切换，比较默认日线与周线的蜡烛或日期粒度。若可切换但周 OHLCV 算错，记录在独立的周线聚合结果项。"}
        if "前复权" in query and criterion["dimension"]=="market" and re.search(r"前复权|复权因子",item):
            anchors=criterion["anchors"]
            unsafe=re.compile(r"(?:价格|复权价|报价|收盘).{0,9}连续(?:性)?")
            if unsafe.search(item) or unsafe.search(anchors):
                keep=lambda text: [clause for clause in re.split(r"[；。]",text)
                                   if clause and not unsafe.search(clause) and "未复权跳变" not in clause]
                safe_item=keep(item)
                if not safe_item:
                    prefix=re.split(r"[，,]",item)[0]
                    safe_item=[prefix] if not unsafe.search(prefix) else ["收盘及 OHLC 采用题设前复权口径与锚定日"]
                criterion={**criterion,"item":"；".join(safe_item)+"。",
                    "anchors":"；".join(keep(anchors)+["以来源因子抽查复权变化前后及锚定日，同口径复算后与图表及明细对照；真实行情的跳空可保留。"])}
        criteria.append(criterion)
    return {**draft,"criteria":criteria}


def has_interaction_request(query):
    # Explicit chart operations in English and mixed-language queries.
    if re.search(r"\b(?:interactive|hover(?:s|ing)?|drag(?:s|ging)?|zoom(?:s|ing)?|"
                 r"click(?:s|ing|able)?|tooltips?|sliders?|panning|toggle(?:s|d)?|"
                 r"switch(?:ing|ed)? between)\b", query, re.I):
        return True
    return re.search(r"交互|悬停|指(?:着|上去)看|鼠标(?:停在|划过|移到)|拖(?:一段|选|着)|浮[窗层]|缩放|放大|滚轮|滑块|滑动|切换|拖[动拽]|框选|点击|点开|平移|联动|十字准星|按钮",query)


def verify_return_comparison_scope(query, text):
    compares_returns=re.search(r"含(?:股息调整|息).{0,18}(?:回报|收益|百分点)|(?:价格|不含息).{0,12}(?:回报|收益).{0,16}(?:含息|股息调整)",text)
    requested=re.search(r"股息调整.{0,15}(?:回报|价|收益)|含息|百分点|(?:股息|分红).{0,15}(?:回报|收益).{0,12}(?:对比|差值)",query)
    fail_if(compares_returns and not requested,
            "do not introduce a comparison of total return versus price return unless the query asks for it; adjusting a chart for dividends is a different requirement")


def verify_adjustment_rule(query, criterion):
    if "前复权" not in query or criterion["dimension"]!="market":
        return
    for text in (criterion["item"],criterion["anchors"]):
        for clause in re.split(r"[。；;]",text):
            if (re.search(r"(?:价格|复权价|报价|收盘).{0,9}连续(?:性)?",clause)
                and re.search(r"核|保持|确认|应该|应|须|满足|正确|比较|是否|(?:前后|跨事件).{0,7}(?:价格|复权价)",clause)
                and not re.search(r"不.{0,4}(?:要求|保证|证明|判断)|不可|不能|并非|跳空可",clause)):
                raise ValueError("cross-event source factors are evidence of the adjustment; quote continuity is not evidence and legitimate gaps are possible")
            same_day=re.search(r"(?:无|非)(?:公司)?(?:行动|除权除息|拆分|分红)(?:发生)?(?:交易)?日",clause)
            price_equality=re.search(r"(?:原始|不复权)(?:OHLC|价|价格)?.{0,12}(?:一致|相同|相等)|(?:一致|相同|相等).{0,12}(?:原始|不复权)(?:价|价格)",clause,re.I)
            if same_day and price_equality and not re.search(r"不等于|不意味着|不保证|并非|不能|锚定日因子相同|因子等于锚定",clause):
                raise ValueError("non-event dates can still differ from raw prices: equality requires the daily factor to equal the anchor factor")


def verify_breakdown(result, query, card_ids):
    entries = result.get("requirements")
    fail_if(not string(result.get("goal")) or not isinstance(entries, list)
            or not 1 <= len(entries) <= 20, "goal and 1-20 requirements required")
    fail_if(not isinstance(result.get("essential_delivery"), bool), "essential_delivery must be boolean")
    ids = set()
    for entry in entries:
        fail_if(not isinstance(entry, dict), "requirement must be an object")
        key = entry.get("id")
        fail_if(not isinstance(key, str) or not re.fullmatch(r"R[1-9]\d*", key)
                or key in ids, "requirement IDs must be unique R1, R2, ...")
        fail_if(entry.get("kind") not in ("explicit", "necessary"), "invalid requirement kind")
        fail_if(not string(entry.get("requirement")) or not string(entry.get("why")),
                f"{key}: requirement and why required")
        quote = entry.get("quote")
        fail_if(not string(quote) or quote not in query, f"{key}: quote must occur in the query verbatim")
        verify_no_contextual_opinion(query, entry["requirement"])
        verify_cleaning_scope(query, entry["requirement"])
        verify_return_comparison_scope(query, entry["requirement"])
        ids.add(key)
    fail_if(not string_ids(result.get("reference_ids"), card_ids), "reference_ids must be valid and unique")
    fail_if(not isinstance(result.get("retrieval_uncertain"), bool), "retrieval_uncertain must be boolean")
    searches = result.get("search_requests")
    fail_if(not isinstance(searches, list), "search_requests must be a list")
    for search in searches:
        fail_if(not isinstance(search, dict) or search.get("requirement_id") not in ids
                or not string(search.get("q")) or not string(search.get("reason")),
                "invalid search request")


def search_query_allowed(text):
    return (
        len(text) <= MAX_SEARCH_LENGTH and "\n" not in text
        and not re.search(r"wiki\.huawei|codehub|(?:^|\W)sk-[A-Za-z0-9]{10,}|[\\/](?:app|data1)[\\/]",
                          text, flags=re.I)
    )


def gather(client, args, breakdown, cards, prompts, trace):
    selected = list(dict.fromkeys(["O01", *breakdown["reference_ids"]]))
    if breakdown["retrieval_uncertain"] and len(trace["calls"]) < args.model_max - 1:
        def verify_additions(answer):
            ids = answer.get("add_ids")
            fail_if(not string_ids(ids, cards.keys()) or len(ids) > 2, "invalid additional references")

        try:
            extra = model_json(client, args, "retrieve", prompts["retrieve"], {
                "requirements": breakdown["requirements"],
                "selected": selected,
                "catalog": [{"id": c["id"], "title": c["title"]} for c in cards.values()],
            }, verify_additions, trace, reserve=1, optional=True)
            selected = list(dict.fromkeys([*selected, *extra["add_ids"]]))
        except ValueError:
            trace.setdefault("notes", []).append("retrieval clarification unavailable, retained original selection")

    trace["selected_references"] = selected
    searches = trace["serper"]
    attempted = set()
    if breakdown["search_requests"] and args.serper_max and not client.serper_base:
        trace.setdefault("notes", []).append("Serper unavailable; used fixed knowledge")
    for request in breakdown["search_requests"] if client.serper_base else ():
        query = request["q"].strip()
        if query in attempted or len(attempted) >= args.serper_max:
            continue
        if not search_query_allowed(query):
            trace.setdefault("notes", []).append("skipped search outside public-query constraints")
            continue
        attempted.add(query)
        row = {"query": query, "requirement_id": request["requirement_id"], "reason": request["reason"]}
        searches.append(row)
        started = time.perf_counter()
        try:
            response = client.search(query, min(args.timeout, 20))
            links = [
                {"title": e.get("title", "")[:200], "url": e["link"]}
                for e in response.get("organic", [])[:5]
                if isinstance(e.get("link"), str) and urllib.parse.urlsplit(e["link"]).scheme in {"http", "https"}
            ]
            row.update(status="unverified_pointers" if links else "no_results", links=links)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            row.update(status="failed", error=API_error(exc))
        finally:
            row["seconds"] = round(time.perf_counter() - started, 3)
            if getattr(args, "verbose", False):
                print(trace["task_id"], "serper", len(searches), row["status"], row["seconds"],
                      row.get("error", ""), file=sys.stderr, flush=True)
    return [cards[key] for key in selected]


def verify_draft(answer, breakdown, references):
    criteria = answer.get("criteria")
    fail_if(not isinstance(criteria, list) or not 3 <= len(criteria) <= 18, "need 3-18 criteria")
    requirements = {r["id"] for r in breakdown["requirements"]}
    covered = set()
    items = set()
    delivery = 0
    for criterion in criteria:
        fail_if(not isinstance(criterion, dict), "criterion must be an object")
        dim = criterion.get("dimension")
        fail_if(not isinstance(dim, str) or dim not in {"delivery", *DIMENSIONS}, "invalid dimension")
        delivery += dim == "delivery"
        weight = criterion.get("weight")
        fail_if(type(weight) is not int or not 1 <= weight <= 5, "weight must be 1-5 integer")
        item, anchors = criterion.get("item"), criterion.get("anchors")
        fail_if(not string(item) or not string(anchors), "criterion needs an item and anchors")
        fail_if(item in items, "duplicate criterion text")
        items.add(item)
        ids = criterion.get("requirement_ids")
        fail_if(not ids or not string_ids(ids, requirements), "invalid criterion requirement_ids")
        covered.update(ids)
        fail_if(not string_ids(criterion.get("reference_ids"), references), "invalid criterion reference_ids")
    fail_if(delivery > 2 or delivery == len(criteria),
            "at most two delivery gates and at least one quality criterion")
    fail_if(breakdown["essential_delivery"] and delivery == 0, "essential delivery needs a delivery gate")
    fail_if(covered != requirements, f"uncovered requirements: {', '.join(sorted(requirements - covered))}")


def prewarm_minimum(query):
    literal = re.search(r"(?:向前|窗外|历史|另取)[^。；\n]{0,32}?至少\s*(\d+)\s*个(?:实际)?交易日[^。；\n]{0,20}?预热", query)
    return int(literal[1]) if literal else None


def verify_numeric_requirements(query, draft):
    if re.search(r"(?:一|1)条收盘",query) and re.search(r"截断|错误(?:口径|做法)",query):
        for c in draft["criteria"]:
            text=c["item"]+" "+c["anchors"]
            fail_if(re.search(r"同\s*(?:一个?|一段)?\s*\d+\s*日(?:窗口|样本|序列)",text) and "均值" in text,
                    "the deliberate single-close comparison uses the same price basis, but must not use the same observation count as the full rolling mean")
    # Explicit historical coverage is different from the rolling-window length.
    minimum = prewarm_minimum(query)
    if minimum is None:
        return
    rules = [x["item"] + " " + x["anchors"] for x in draft["criteria"] if x["dimension"] != "delivery"]
    adequate = any("预热" in line and re.search(rf"(?:至少|不少于|≥)\s*{minimum}\s*个?(?:实际)?交易日",line) for line in rules)
    disagree = {int(number) for line in rules for number in re.findall(
        r"预热(?:历史|日数|天数|样本)?\s*(?:不足|低于|少于|最少|至少)\s*(\d+)\s*个?(?:实际)?(?:交易)?日", line
    ) if int(number) != minimum}
    fail_if(not adequate or bool(disagree),
            f"the query requires at least {minimum} historical trading days of preparation; "
            "keep this exact threshold in items and anchors, separate from the rolling-window length")


def missing_research_criteria(query, draft):
    results=[c["item"] for c in draft["criteria"] if c["dimension"]=="result"]
    if (re.search(r"量价关系|价量关系|量价背离|放量滞涨|成交量.{0,12}(?:同向|同步|一块儿动)|放量.{0,10}(?:滞涨|没怎么走|未涨|不涨)",query)
            and not any(re.search(r"量价|价量|放量|量增|背离|共变",t) for t in results)):
        yield ("回答题设的量价关系问题，并以同区间数据支撑判断。",
               "按问题核对成交量与价格变化的比较基准，若要求定位异动则核验对应日期及数值。允许有依据的无匹配结论，接受附件或最终答复。")
    quarterly=re.search(r"季度.{0,25}(?:趋势|演化|表现|比较|变化)|(?:比较|对比).{0,12}季度",query)
    gap_contribution=re.search(r"隔夜跳空.{0,23}(?:贡献|影响|作用|归因)",query)
    if quarterly and not any("季度" in text for text in results):
        yield ("对比题设区间内的季度走势，解释季度之间的趋势演变并给出可核查的依据。",
               "从同口径日线复算各季度的已披露起讫交易日和收益或关键高低点。允许首收至末收或上季末收至本季末收的明确一致口径，不用一种口径的结果否定另一种。")
    if gap_contribution and not any(re.search(r"隔夜|跳空",text) and re.search(r"贡献|影响|作用|归因|分解",text) for text in results):
        yield ("量化隔夜跳空对整段区间表现的贡献，并说明它与整段回报及其余价格变化的关系。",
               "用同口径开盘、前收和当日收盘复核分解。若回报取首收至末收，隔夜因子为当日开/昨收、日内因子为当日收/当日开，对首收之后各日连乘并回配整段收益。可接受端点一致且可复算的等价归因，前三跳空标记本身无法完成这个比较。")
    if "周线" in query and "聚合" in query and not any(re.search(r"周线聚合|周线.{0,10}(?:OHLCV|开高低收)|周[线K].{0,20}聚合|(?:交易周|自然周).{0,8}聚合",text) for text in results):
        yield ("周线 OHLCV 是日线按交易周正确聚合的结果。",
               "用实际日线抽查两个周窗，有非完整周时含一组。周开为首日开，周高为日高最大，周低为日低最小，周收为末日收，周量为日量之和。周频错误归本项，独立于日频全区间收益和回撤。")
    if re.search(r"哪个月.{0,18}(?:反弹|回撤)|哪几个月.{0,12}(?:涨跌|回撤)",query) and re.search(r"整段.{0,16}(?:某一个月|单月)",query) and not any(re.search(r"跨月|横向|整段.{0,14}(?:单月|月度)",text) for text in results):
        yield ("能核对各月回撤和反弹差异，并对照整段表现与代表月份。",
               "用同口径日线复算两个表现有区别的月份及整段的收益与回撤，结合各月对照核认反弹最强及回撤较深月份。可通过图表、明确的月视图数值或正式交付说明复核，不强制文字报告。")


def include_required_evidence(query, office, items):
    """Keep query-specific calculation checks that must survive drafting and refinement."""
    def bind(dimension, pattern, addition):
        matches = [x for x in items if (dimension is None or x["dimension"]==dimension)
                   and re.search(pattern,office[x["office_index"]]["item"],re.I)]
        if not matches:
            return
        match=max(matches,key=lambda x:x["weight"])
        entry=office[match["office_index"]]
        entry["anchors"] += " 独立验收：" + addition

    if re.search(r"含股息调整价|含股息调整回报|含息回报",query):
        bind("result",r"(?<!不)(?:含股息|含息)|股息调整回报",
             "以核过的同口径含息价格首末端点独立计算末值÷首值−1，并与独立计算的价格回报取百分点差。只对候选报告的两个数做相减不能证明含息口径正确。")
    if "前复权" in query:
        bind("market",r"前复权|复权因子|复权价",
             "若来源采用累乘复权因子，前复权价 = 原价 × 当日因子 ÷ 锚定日因子。锚定日为1仅指归一化比值，原始累计因子无须等于1。当日无公司行动时仍可能与原价不同；只有两个因子相同才可直接等同。抽查因子变化两边及锚定日。")
    if re.search(r"(?<![A-Za-z])MA\s*\d+|均线",query,re.I):
        bind("result",r"MA\s*\d+|均线",
             "使用未舍入的同口径源收盘逐个复算题设的每条均线，抽查观察窗首个可计算点及一个非首尾点。含当日的长度窗口只取符合要求的可用日期，核对预热不混入观察窗。")
    minimum = prewarm_minimum(query)
    if minimum is not None:
        bind(None,r"预热|完整.*MA",
             f"另从原始取数范围/预热记录统计观察窗首日之前的去重实际交易日期，必须至少有 {minimum} 个。"
             "这一覆盖要求单独核验，不能用复算首个指标所需的较短窗口代替。")
    if len(re.findall(r"20\d{2}-\d{2}-\d{2}",query))>=2:
        bind("market",r"交易日|观察窗|日期范围",
             "将实际日期与可信行情或交易日历在题设窗口内的应有日期集合核对，查头尾和中间缺口。合法的数据缺失按题面查证和披露；只检查日期未越界不能证明覆盖完整。")


def bind_financial_checks(query, office, items, checks):
    """Attach once to a relevant owner, never create a new scored requirement."""
    owners = {
        "M11": (r"贡献|集中|收益分布|分解|归因",),
        "K1": (r"结论|研判|趋势|贡献|归因|筛选|入选|选择理由|量价关系", r"分析(?!时段|窗口|周期|区间)"),
        "B9": (r"停牌|盘中|交易状态|短周", r"交易日|窗口|周线"),
        "B1/B2/B7/M7": (r"VWAP|成交额|量额", r"股数|(?<!不)复权|拆股"),
    }
    for check in checks:
        candidates = [office[i["office_index"]] for i in items if i["dimension"] in ("market","result","evidence")]
        target = next((r for pattern in owners[check["id"]] for r in candidates
                       if re.search(pattern, r["item"], re.I)), None)
        if target and check["rule"] not in target["anchors"]:
            target["anchors"] += " 仅在题设适用时核验。" + check["rule"]


def build_outputs(task_id, query, result, checks=()):
    result=scope_criteria(query,result)
    criteria = result["criteria"]
    office = []
    gates = {}
    items = []
    for criterion in criteria:
        gate = criterion["dimension"] == "delivery"
        if gate and gates:
            continue
        index=len(office)
        id = f"r{index + 1:02d}"
        if gate:
            office.append({
                "type": "gated",
                "item": "在题面指定环境可打开主交付，并实际绘制出可辨识的K线主图。",
                "anchors": "按题面明确的运行、离线或单文件约束实测。仅缺主交付、无法打开或主图不渲染时判此门槛失败。标的、时间范围、副图、统计、明细与局部体验由相应质量条目评分。",
            })
        else:
            office.append({"type": "non-gated", "item": criterion["item"], "anchors": criterion["anchors"]})
        if gate:
            gates[id] = index
        else:
            items.append({"id": id, "office_index": index, "dimension": criterion["dimension"],
                          "weight": criterion["weight"]})
    for item,anchors in missing_research_criteria(query,result):
        index=len(office)
        office.append({"type":"non-gated","item":item,"anchors":anchors})
        items.append({"id":f"r{index+1:02d}","office_index":index,"dimension":"result","weight":5})
    if re.search(PRICE_EXPORT,query) and not any("导出" in entry["item"] and re.search(r"切换|同步",entry["item"]) for entry in office):
        index=len(office)
        office.append({"type":"non-gated","item":"切换报价口径后，导出的逐日明细与当前图表口径同步。",
                       "anchors":"在原始与前复权两态分别实际导出明细，核对行数和对应交易日及 OHLCV。用同一日期对照当前图表；对因子不等于基准的日期验证导出的价格确实随状态更新。控件存在不能替代实际导出。"})
        items.append({"id":f"r{index+1:02d}","office_index":index,"dimension":"interaction","weight":4})
    include_required_evidence(query, office, items)
    bind_financial_checks(query, office, items, checks)
    has_tooltip_item=any(item["dimension"]=="interaction" and re.search(r"悬停|浮窗|提示框",office[item["office_index"]]["item"])
                        for item in items)
    for item in items:
        entry = office[item["office_index"]]
        if has_tooltip_item and re.match(r"^(?:逐日)?(?:行情表|明细表|逐日明细)",entry["item"]) and "浮窗" not in entry["item"]:
            parts=re.split(r"([；。])",entry["anchors"])
            entry["anchors"]="".join(parts[i]+(parts[i+1] if i+1<len(parts) else "")
                for i in range(0,len(parts),2) if not re.search(r"浮窗|悬停|提示框",parts[i]))
            if not entry["anchors"].strip():
                entry["anchors"]="直接检查明细表中的列、格式及与题设行情的对应关系。"
        if item["dimension"] == "visual" and re.search(MONTHLY_VIEW,query) and (
            re.search(r"极值|统计标签|坐标轴|标注",entry["item"])
            and not re.search(MONTHLY_VIEW,entry["item"]+entry["anchors"])
        ):
            entry["anchors"] += " 同时查看至少一个实际切换后的月度视图，检验当月视图中题面要求的标注和坐标轴能否读清。"
        if item["dimension"] == "visual" and (
            re.search(r"(?:图上|图中|图内|标出|标注).{0,22}(?:最高|最低|高低点|高点|低点|峰谷|极值)|(?:最高|最低|高低点|高点|低点|峰谷|极值).{0,24}(?:图上|图中|标出|标注)", query)
            and re.search(r"(?:最高|最低|高低点|峰谷|极值).{0,20}(?:标注|标签|气泡|图内)|(?:标注|标签|气泡|图内).{0,18}(?:最高|最低|高低点|峰谷|极值)", entry["item"] + entry["anchors"])
        ):
            entry["anchors"] += (" 判分档位：题面明确要求图中标出的高低点，若相应图内标注缺失、空白或不可辨识，"
                                 "该视觉项判失败。摘要卡片上的值不能替代图内要求。"
                                 "仍能读到必需标注和关键数据的局部拥挤或轻微重叠判部分满足。")
            if len(chart_symbols(query))>=2:
                entry["anchors"] += " 分别核对两只标的的图表画面。允许并列画布或切换标的。"
    qc_coverage=bind_coverage(query,office,gates,items)
    axis=next(check for check in qc_coverage if check["check_id"]=="axis_overlays")
    axis_owner=next(item["office_index"] for item in items if item["id"]==axis["item_id"])
    if re.search(r"悬停|鼠标停|悬浮|浮窗|提示框|十字",query):
        office[axis_owner]["anchors"]+=" 在实测悬停提示状态检查必要轴刻度和浮窗有没有实质遮挡或裁切。"
    if re.search(r"收益分布|涨幅分布|贡献了|归一化走势|水下曲线",query):
        office[axis_owner]["anchors"]+=" 实际提供的研究附图同样核查必要的刻度、标签与图例。允许可复核的文字或数据解释代替额外图表。"
    marker=next((check for check in qc_coverage if check["check_id"]=="extreme_markers"), None)
    if marker:
        if re.search(PRICE_EXPORT,query):
            marker["states"]=["quote_raw","quote_adjusted"]
        for item in items:
            entry=office[item["office_index"]]
            if item["dimension"]=="interaction" and re.search(r"悬停|浮窗|提示框",entry["item"]) and re.search(
                    r"气泡|(?:最高|最低|极值).{0,10}(?:标注|标记)",entry["item"]):
                entry["anchors"]+=" 本项只按实测浮窗与交互判分，图内高低点气泡由独立视觉项核对。"
    from kline.legacy.human_qc import probes
    from kline.generation.kline_qc_coverage import compile_plan
    return (
        {"task_id": task_id, "query": query, "rubrics_optimized": office},
        {"query_id": task_id, "query_sha256": digest(query),
         "rubrics_sha256": digest(json.dumps(office, ensure_ascii=False, sort_keys=True)),
         "required_floor": list(gates), "gate_positions": gates, "items": items,
         "qc_coverage": qc_coverage, "human_review": probes(query), "evidence_plan": compile_plan(items)},
    )


def financial_checks(query, cards):
    return [check for card in cards.values() for check in card.get("checks", [])
            if re.search(check["when"], query, re.I)]


def generate(path, client, args, cards, prompts):
    trace = {"task_id": path.stem, "calls": [], "serper": []}
    full_args=args
    if getattr(args,'atomic',False):
        from copy import copy
        args=copy(args)
        args.model_max-=1
    try:
        query = path.read_text(encoding="utf-8-sig").strip()
        fail_if(not query, "empty query")
        excluded=set()
        if not has_interaction_request(query):
            excluded.update({"I01","I02","I03"})
        if not has_cleaning_request(query):
            excluded.add("F08")
        cards={key:card for key,card in cards.items() if key not in excluded}
        # Archived queries have no guaranteed as-of timestamp.
        scope_note = " 只按题面或所给时间戳判断时点。不可根据模型知识截止日推定题面日期属于未来；无明确依据时不得要求模拟、推演或替换真实行情。未知证券、上市状态或更名不得凭记忆断言不存在，按可用证据核验。没有指定精度时按实际展示位数正确舍入，不强制额外小数位。"
        prompts = {k: v + scope_note if k in ("decompose", "draft", "draft_revision") else v
                   for k, v in prompts.items()}
        checks = financial_checks(query, cards)
        cards = {k: {f: v for f, v in card.items() if f != "checks"} for k, card in cards.items()}
        catalog = [{"id": c["id"], "title": c["title"]} for c in cards.values()]
        breakdown = model_json(client, args, "decompose", prompts["decompose"],
                               {"query": query, "catalog": catalog},
                               lambda value: verify_breakdown(value, query, cards), trace, reserve=1)
        trace["breakdown"] = breakdown
        references = gather(client, args, breakdown, cards, prompts, trace)
        applicable=applicable_checks(query)
        required_ids={rule for check in applicable for rule in check.rule.split("/")}
        selected={c["id"] for c in references}
        additional=[card for key,card in cards.items() if key in required_ids-selected]
        references.extend(additional)
        trace["coverage_reference_ids"]=[card["id"] for card in additional]
        selected={c["id"] for c in references}
        context = {
            "query": query,
            "goal": breakdown["goal"],
            "essential_delivery": breakdown["essential_delivery"],
            "requirements": breakdown["requirements"],
            "references": references,
            "applicable_product_qc":[c.item for c in applicable if c.item],
            "serper_unverified_pointers": trace["serper"],
        }
        def validate(value):
            value=scope_criteria(query,value)
            verify_draft(value, breakdown, selected)
            verify_numeric_requirements(query, value)
            zoom_requested=re.search(r"可缩放|能放大|支持缩放|滚轮缩放|内置滚轮|能缩放",query)
            zoom_exempt=re.search(r"(?:不用|无需|不要求|不需要)[^。；！]{0,8}缩放",query)
            operations=[c["item"]+" "+c["anchors"] for c in value["criteria"] if c["dimension"]=="interaction"]
            fail_if(zoom_requested and not zoom_exempt and not any(re.search(r"缩放|放大",text) for text in operations),
                    "cover the query's explicit zoom as an interaction criterion, separate from the delivery gate")
            for criterion in value["criteria"]:
                verify_adjustment_rule(query, criterion)
                verify_cleaning_scope(query, criterion["item"] + " " + criterion["anchors"])
                verify_return_comparison_scope(query, criterion["item"] + " " + criterion["anchors"])
                fail_if(criterion["dimension"]=="interaction" and not has_interaction_request(query),
                        "HTML or visible daily values alone do not require interactions. Use a view, evidence or visual criterion that accepts a static readable implementation.")
                if criterion["dimension"]=="result":
                    verify_no_contextual_opinion(query, criterion["item"])

        qc_prompt=" 将 applicable_product_qc 的检查落实到验收锚点和分级。可合并同一质量结果。reference_ids 只能填 references 中的真实 id，可以留空。不要把复权报价扩大成题面未要求的含息收益比较。"
        trace["financial_checks"] = [c["id"] for c in checks]
        if checks:
            context["financial_checks"] = [c["rule"] for c in checks]
            qc_prompt += " financial_checks 仅用来细化题面已有验收项的 anchors。无适用证据则略过，禁止据此新增需求、评分项或限定交付载体。"
        static_scope = "" if has_interaction_request(query) else " 本题未要求操作。不要生成 interaction 维度；可读取的静态图表属于 visual。"
        if any(check.id=="extreme_markers" for check in applicable):
            qc_prompt+=" 图内峰谷标记单列视觉项，浮窗字段归交互项。题目要求的数值按同标的同日同口径检查。"
        if any(check.id=="daily_label_color" for check in applicable):
            qc_prompt+=" 蜡烛按开收判颜色与图内日涨跌幅标签按正负判颜色各用一条视觉 rubric，分别核验。"
        draft = model_json(client, args, "draft", prompts["draft"]+qc_prompt+static_scope, context, validate, trace)
        if len(trace["calls"]) < args.model_max and prompts.get("draft_revision"):
            trace["draft_before_revision"] = draft
            try:
                draft = model_json(client, args, "draft", prompts["draft_revision"]+qc_prompt+static_scope,
                                   {**context, "draft": draft}, validate, trace, optional=True)
            except ValueError:
                trace.setdefault("notes", []).append("draft refinement unavailable; kept validated draft")
        trace["draft"] = draft
        office, reward_map=build_outputs(path.stem, query, draft, checks)
        trace["qc_coverage"]=reward_map["qc_coverage"]
        if getattr(full_args,'atomic',False):
            from kline.generation.rubric_atoms import PROMPT,request,compile_atoms
            reply=model_json(client,full_args,"atomize",PROMPT,request(query,office),
                             lambda d:compile_atoms(office,reward_map,d),trace)
            reward_map['atoms']=compile_atoms(office,reward_map,reply)
            trace['atom_count']=len(reward_map['atoms'])
        return office, reward_map, trace
    except (OSError, ValueError) as exc:
        trace["error"] = API_error(exc)
        return None, None, trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queries", nargs="+", type=Path, help="UTF-8 query TXT files or directories")
    parser.add_argument("--config", type=Path, default=ROOT.parent / "LLM_serper_config")
    parser.add_argument("--serper-config", type=Path, help="optional separate configuration containing Serper settings")
    parser.add_argument("--model", default="deepseek-v4.1-flash-1017")
    parser.add_argument("--fallback-model", action="append", default=[])
    parser.add_argument("--model-max", type=int, default=20, help="shared call budget per query across stages")
    parser.add_argument("--serper-max", type=int, default=8, help="public search budget per query")
    parser.add_argument("--max-tokens", type=int, default=6500)
    parser.add_argument("--timeout", type=float, default=90)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--atomic",action=argparse.BooleanOptionalAction,default=None,help="Compile parent-linked S0/S1/S2 atoms into --reward-map")
    parser.add_argument("--reward-map", type=Path)
    parser.add_argument("--trace", type=Path, help="stage data, timing and API usage")
    args = parser.parse_args()
    if args.atomic is None:args.atomic=bool(args.reward_map)
    try:
        fail_if(args.atomic and (not args.reward_map or args.model_max<3),"--atomic requires --reward-map and at least three model calls")
        fail_if(args.model_max < 2 or args.serper_max < 0 or args.jobs < 1 or args.timeout <= 0 or args.max_tokens < 1,
                "invalid concurrency or budgets")
        paths = [f for q in args.queries for f in (sorted(q.glob("*.txt")) if q.is_dir() else [q])]
        fail_if(not paths or len({p.stem for p in paths}) != len(paths), "need queries with unique task IDs")
        output_paths = [p.resolve() for p in (args.output, args.reward_map, args.trace) if p is not None]
        protected = [args.config.resolve(), *(p.resolve() for p in paths + ([args.serper_config] if args.serper_config else [])),
                     ROOT / "resources/kline_rubric_knowledge.json", ROOT / "resources/kline_rubric_prompts.json"]
        fail_if(len(set(output_paths)) != len(output_paths) or set(output_paths) & set(protected),
                "inputs, configuration and output paths must be distinct")
        args.models = [args.model, *args.fallback_model]
        client = Services.load(args.config)
        if args.serper_config:
            search = Services.load(args.serper_config)
            client = Services(client.model_base, client.model_key, search.serper_base, search.serper_key)
        kb = read_json(ROOT / "resources/kline_rubric_knowledge.json")
        cards = {card["id"]: card for card in kb["cards"]}
        prompts = read_json(ROOT / "resources/kline_rubric_prompts.json")
        fail_if(any(re.search(r"\?{5,}",value) for value in prompts.values()),
                "rubric prompt appears to contain text encoding damage")
        finished = {}
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            pending = {pool.submit(generate, path, client, args, cards, prompts): i
                       for i, path in enumerate(paths)}
            for future in as_completed(pending):
                finished[pending[future]] = future.result()
                if args.trace:
                    write_file(args.trace, {
                        "version": VERSION, "knowledge": kb["version"], "prompts": prompts["version"],
                        "limits": {name: getattr(args, name) for name in
                                   ("model_max", "serper_max")},
                        "tasks": [finished[i][2] for i in sorted(finished)],
                    })
        results = [finished[i] for i in range(len(paths))]
        ok = [result for result in results if result[0] is not None]
        if len(ok) != len(results):
            failures = [r[2]["task_id"] + ": " + r[2]["error"] for r in results if r[0] is None]
            raise ValueError("batch incomplete: " + "; ".join(failures))
        bundles, mapping, _ = zip(*ok)
        write_file(args.output, list(bundles) if len(bundles) > 1 else bundles[0])
        if args.reward_map:
            write_file(args.reward_map, {
                "rubric_version": VERSION, "knowledge": kb["version"], "prompts": prompts["version"],
                "dimensions": DIMENSIONS, "ratings": RATINGS, "caps": CAPS, "tasks": list(mapping),
            })
    except (OSError, ValueError) as exc:
        parser.exit(2, f"error: {exc}\n")
    print(f"{len(results)} tasks, {sum(len(r[2]['calls']) for r in results)} model calls, "
          f"{sum(len(r[2]['serper']) for r in results)} Serper calls", file=sys.stderr)


if __name__ == "__main__":
    main()
