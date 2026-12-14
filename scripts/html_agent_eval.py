"""Agent with HTML verification against the bare model, scored with the html_compare tests (which the agent does not see).

Usage: python -I scripts/html_agent_eval.py <label> [--moe] [--steps 6]
"""
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")
import agent as ag  # noqa: E402
import html_compare as hc  # noqa: E402

ROOT = hc.ROOT
PORT = hc.PORT


def score(code, v, out):
    test = out / f"{v}_test.html"
    test.write_text(re.sub(r"</body>", lambda m: hc.TEST_JS + "</body>", code, count=1, flags=re.I) if re.search(r"</body>", code, re.I) else code + hc.TEST_JS, encoding="utf-8")
    res = hc.chrome(test, shot=str(out / f"{v}.png"))
    st = hc.static_checks(code, v == "v2")
    rows = [(n, ok) for n, ok in (res or []) if "(literal)" not in n and (v == "v2" or "(v2)" not in n)]
    if v == "v2":
        rows = [(n, ok) for n, ok in rows if n != "accent 1"]
    return {"passed":sum(ok for _, ok in rows) + sum(ok for _, ok in st), "total": len(rows) + len(st), "runs": res is not None,
            "failures": [n for n, ok in rows + st if not ok]}


def main():
    label, moe = sys.argv[1], "--moe" in sys.argv
    steps = int(sys.argv[sys.argv.index("--steps") + 1]) if "--steps" in sys.argv else 6
    out = ROOT / "data" / "html" / f"{label}_agent"
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=hc.NOWIN)
    time.sleep(2)
    log = open(ROOT / "tools" / f"html_agent_{label}.log", "w")
    srv = subprocess.Popen([sys.executable, "-I", str(ROOT / "scripts" / "serve.py"), str(PORT)] + (["--moe"] if moe else []), stdout=log, stderr=subprocess.STDOUT, creationflags=hc.NOWIN)
    info = {"label": label, "moe": moe}
    try:
        for _ in range(900):
            try:
                with urllib.request.urlopen(f"http://localhost:{PORT}/health", timeout=3) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(1)
        t0 = time.time()
        r1 = ag.agent(hc.SPEC1, "html", steps=steps, port=PORT, log=lambda s: print(f"  [{label} v1] {s}", flush=True))
        t1 = time.time() - t0
        task2 = (hc.SPEC1 + "\n\nYour current version of the page:\n```html\n" + r1["code"] + "\n```\n\nApply these changes to your current version and return the COMPLETE page"
                 "(the original requirements still apply):\n" + hc.SPEC2.split("Changes:", 1)[1])
        t0 = time.time()
        r2 = ag.agent(task2, "html", steps=steps, port=PORT, log=lambda s: print(f"  [{label} v2] {s}", flush=True), spec=hc.SPEC1 + "\n" + hc.SPEC2)
        t2 = time.time() - t0
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(srv.pid)], capture_output=True, creationflags=hc.NOWIN)
        subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=hc.NOWIN)
    for v, r, secs in (("v1", r1, t1), ("v2", r2, t2)):
        (out / f"{v}.html").write_text(r["code"], encoding="utf-8")
        info[v] = score(r["code"], v, out) | {"steps": r["steps"], "verified_by_agent": r["verified"], "seconds": round(secs), "trace": r["log"]}
        d = info[v]
        print(f"{label} {v}: {d['passed']}/{d['total']} | steps {d['steps']} | agent says verified={d['verified_by_agent']} | {d['seconds']} s | failing: {d['failures']}", flush=True)
    (out / "result.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
