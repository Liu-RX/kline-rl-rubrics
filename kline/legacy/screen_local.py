"""Run the supplied screening engine from an isolated Windows-compatible copy."""
import shutil
import hashlib
import subprocess
import sys
from kline.scoring.atomic import ROOT, queries, read, save

BASE = ROOT/"evaluation/combined"
SOURCE = ROOT.parent/"finance_kline_screening(1)/finance_kline_screening"
DELIVERY = "pangu_stage2_kline_delivery_20261208"
DATA = ROOT.parent/"1209-SFTcheckpoint-rollout"/DELIVERY/DELIVERY


def prepare():
    engine = BASE/"engine"
    shutil.copytree(SOURCE, engine, dirs_exist_ok=True)
    provenance = (SOURCE/"provenance/upstream_sources.json").read_text("utf8")
    for path in (engine/"src/probes").glob("*.js"):
        if not path.stat().st_size:
            backup = ROOT.parent/"general-agent/modules/04-finance/kline-screening/src/probes"/path.name
            data = backup.read_bytes().replace(b"\r\n", b"\n")
            if hashlib.sha256(data).hexdigest() not in provenance:
                raise ValueError(path.name)
            path.write_bytes(data)
    if sys.platform == "win32":
        cache = engine/"src/resource_cache.py"
        code = cache.read_text("utf8").replace("import fcntl", "")
        cache.write_text(code.split("async def remote_asset(url):")[0] +
                         'async def remote_asset(url):\n    raise ResourceFetchError("offline")\n', "utf8")
        path = engine/"src/screening.py"
        code = path.read_text("utf8").replace("pw.chromium.launch(", 'pw.chromium.launch(channel="msedge", ')
        code = code.replace("previous = signal.signal(signal.SIGALRM, expired)", "pass")
        code = code.replace("signal.alarm(seconds)", "").replace("signal.alarm(0)", "pass")
        code = code.replace("signal.signal(signal.SIGALRM, previous)", "")
        path.write_text(code, "utf8")
    return engine


if __name__ == "__main__":
    engine = prepare()
    rows = []
    for q in queries():
        for r in q["runs"]:
            key = r["run_id"]
            result = read(ROOT/"evaluation/atomic/release"/key/"result.json")
            name = r["pages"][0]
            html = DATA/"tasks"/key/"workspace"/name
            if hashlib.sha256(html.read_bytes()).hexdigest()!=result["inputs"]["files"][name]:
                raise ValueError("Refresh browser evidence for "+key)
            entry = dict(tid=key, root=str(DATA/"tasks"/key/"workspace"), entry=name,
                         question=q["query"], html_sha256=result["inputs"]["files"][name])
            rows.append(dict(key=key, entry=entry, rules=[], artifacts=[]))
    manifest = BASE/"manifest.json"
    if (BASE/"screen_v10/results/SUMMARY.json").exists() and read(manifest)==rows:
        print("Reusing completed screening for identical manifest")
        sys.exit(0)
    save(manifest, rows)
    subprocess.run([sys.executable, "-X", "utf8", engine/"run.py", "screen", "--manifest",manifest,
                    "--work-root",BASE/"screen_v10", "--concurrency","10","--workers","5","--timeout","120"],check=True)
