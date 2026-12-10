"""Orquesta la prueba A/B completa: servidor sin drafter + base, luego servidor con drafter + full.

Uso: python -I scripts/run_ab.py [--langs ...] [--limit N]
Cada condición arranca y para su propio llama-server (la VRAM no da para dos 7B a la vez).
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
    os.environ["NGM_MOE"] = "1"  # lo hereda serve.py: el modelo grande MoE en vez del 7B


def server(port, plain):
    log = ROOT / "tools" / f"ab_server_{port}.log"
    f = open(log, "w")
    cmd = [PY, "-I", str(ROOT / "scripts" / "serve.py"), str(port)] + (["--plain"] if plain else [])
    p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, creationflags=NOWIN)
    for _ in range(600):
        if "listening" in log.read_text(errors="ignore"):
            return p
        if p.poll() is not None:
            raise RuntimeError(f"server {port} murió: {log.read_text(errors='ignore')[-400:]}")
        time.sleep(1)
    raise TimeoutError("server no arrancó")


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
