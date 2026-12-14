"""Runs the full A/B test: server without drafter + base, then server with drafter + full.

Usage: python -I scripts/run_ab.py [--langs ...] [--limit N]
Each condition starts and stops its own llama-server (VRAM does not fit two 7B models at once).
"""
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
PY = sys.executable
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
only = sys.argv[sys.argv.index("--cond") + 1] if "--cond" in sys.argv else None
extra = [a for i, a in enumerate(sys.argv[1:], 1) if a not in ("--cond", "--moe") and sys.argv[i - 1] != "--cond"]
import os
if "--moe" in sys.argv:
    os.environ["NGM_MOE"] = "1"  # inherited by serve.py: the large MoE model instead of the 7B


def server(port, plain):
    log = ROOT / "tools" / f"ab_server_{port}.log"
    f = open(log, "w")
    cmd = [PY, "-I", str(ROOT / "scripts" / "serve.py"), str(port)] + (["--plain"] if plain else [])
    p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, creationflags=NOWIN)
    for _ in range(600):
        if "listening" in log.read_text(errors="ignore"):
            return p
        if p.poll() is not None:
            raise RuntimeError(f"server {port} died: {log.read_text(errors='ignore')[-400:]}")
        time.sleep(1)
    raise TimeoutError("server did not start")


def stop(p):
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, creationflags=NOWIN)
    subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=NOWIN)
    time.sleep(3)


for cond, port, plain in (("base", 8090, True), ("full", 8089, False)):
    if only and cond != only:
        continue
    srv = server(port, plain)
    try:
        subprocess.run([PY, "-I", str(ROOT / "scripts" / "ab_eval.py"), "--cond", cond, "--port", str(port)] + extra, check=False)
    finally:
        stop(srv)
