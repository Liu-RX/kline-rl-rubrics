"""Run the source K-line screening rules locally with Edge on Windows."""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
import errno
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

if os.name == "nt":
    import msvcrt

    def flock(handle, operation):
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK if operation == 8 else msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if operation != 8 and exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                raise BlockingIOError from exc
            raise

    sys.modules["fcntl"] = SimpleNamespace(flock=flock, LOCK_EX=2, LOCK_NB=4, LOCK_UN=8)

PROJECT = Path(__file__).resolve().parents[2]
MODULE = PROJECT.parent / "general-agent/modules/04-finance/kline-screening"
sys.path.insert(0, str(MODULE / "src"))
import screening


def child_analyze():
    import analyze_v5 as engine
    row, capture, digest = json.load(sys.stdin)
    path = Path(capture) / row["entry"]["tid"]
    try:
        raw = json.loads((path / "raw.json").read_text(encoding="utf-8"))
        screening.check_capture(raw, row, path, digest)
        result = engine.analyze_dir(path, row["entry"])
    except (OSError, ValueError, KeyError) as exc:
        result = screening.unknown(row, f"{type(exc).__name__}: {exc}")
    result = engine.inherit_original_gates(result, row)
    result["source_key"] = row["key"]
    print(json.dumps(result, ensure_ascii=False))


def analyze(row, capture, digest):
    try:
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(Path(__file__).resolve()), "--worker"],
            input=json.dumps([row, str(capture), digest]), capture_output=True, text=True,
            encoding="utf-8", timeout=50, check=True,
        )
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        return screening.unknown(row, "analysis_deadline_exceeded")
    except (subprocess.CalledProcessError, ValueError) as exc:
        return screening.unknown(row, type(exc).__name__)


def main():
    if sys.argv[1:] == ["--worker"]:
        child_analyze()
        return
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "split", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--jobs", type=int, default=5)
    args = parser.parse_args()
    dataset = args.dataset.resolve()
    split = json.loads(args.split.read_text(encoding="utf-8-sig"))
    queries = set(split["secondary_comparison"])
    rows = []
    for run in json.loads((dataset / "index.json").read_text(encoding="utf-8-sig")):
        if run["query_id"] not in queries:
            continue
        workspace = dataset / run["path"] / "workspace"
        html, = [name for name in run["delivered_files"] if name.lower().endswith(".html")]
        query = (dataset / "queries" / (run["query_id"] + ".txt")).read_text(encoding="utf-8-sig")
        rows.append({"key": run["run_id"], "entry": {"tid": run["run_id"], "root": str(workspace),
                      "entry": html, "question": query,
                      "html_sha256": screening.sha((workspace / html).read_bytes())}, "rules": [], "artifacts": []})
    work = screening.configure(args.out)
    declared = screening.environment()
    declared.update(browser_channel="msedge", runner_sha256=screening.sha(Path(__file__).read_bytes()))
    digest = screening.sha(screening.canonical({"files": screening.engine_files(), "environment": declared}))
    screening.write_json(work / "manifest.json", {"rows": rows, "environment": declared, "engine_sha256": digest})
    rows = screening.load_manifest(work / "manifest.json")
    from playwright.async_api import BrowserType
    launch = BrowserType.launch

    async def launch_edge(self, **kwargs):
        return await launch(self, channel="msedge", **kwargs)

    BrowserType.launch = launch_edge
    capture = work / "capture"
    asyncio.run(screening.capture_rows(rows, capture, digest, args.jobs))
    records = []
    with ThreadPoolExecutor(args.jobs) as pool:
        results = pool.map(lambda row: analyze(row, capture, digest), rows)
        for row, result in zip(rows, results):
            screening.write_json(work / "items" / (row["key"] + ".json"), result)
            corrected = result["corrected"]
            records.append({"run_id": row["key"], "decision": corrected["decision"],
                            "matched_rules": corrected.get("matched_rules", []),
                            "review_reasons": corrected.get("review_reasons", []),
                            "gates": result["proof"].get("gates", [])})
    screening.write_json(work / "summary.json", {"records": records, "engine_sha256": digest})
    print({status: sum(r["decision"] == status for r in records) for status in ("pass", "fail", "unknown")})


if __name__ == "__main__":
    main()
