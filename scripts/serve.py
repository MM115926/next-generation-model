"""Start llama-server with the best measured configuration (7B Q4 + 0.5B drafter, p-min 0.5).

Usage: python -I scripts/serve.py [port] [--moe] [--ctx=N] [--plain]    OpenAI-compatible API at /v1
--plain: the 7B only, no drafter (the "no improvements" condition of the A/B test).
"""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
BLOBS = pathlib.Path.home() / ".ollama" / "models" / "blobs"


def ollama_blob(tag):
    """Path of the GGUF of an Ollama model (Ollama blobs are GGUF)."""
    name, _, ver = tag.partition(":")
    for m in (pathlib.Path.home() / ".ollama" / "models" / "manifests").rglob(ver):
        if m.parent.name == name:
            for layer in json.loads(m.read_text())["layers"]:
                if layer["mediaType"].endswith("model"):
                    return str(BLOBS / layer["digest"].replace(":", "-"))
    raise FileNotFoundError(tag)


args = [a for a in sys.argv[1:] if not a.startswith("--")]
plain = "--plain" in sys.argv
moe = "--moe" in sys.argv or os.environ.get("NGM_MOE") == "1"
port = args[0] if args else "8089"
# context size in tokens: --ctx=N, or NGM_CTX for whatever starts the server on its own (agent, MCP, apps)
ctx = next((int(a[6:]) for a in sys.argv[1:] if a.startswith("--ctx=")), None) or int(os.environ.get("NGM_CTX") or 0) or None
own_build = ROOT / "tools" / "llama_moe" / "llama-server.exe"  # own build: the expert cache is planned on the GPU
cmd = [
    os.environ.get("NGM_SERVER") or str(own_build if moe and own_build.exists() else ROOT / "tools" / "llama" / "llama-server.exe"),
    "-m", ollama_blob("qwen2.5-coder:7b"), "-ngl", "99", "-c", str(ctx or 20480), "-np", "1",
    "--port", port, "--no-webui",
]
ctx_moe = ctx or 8192
# the conversation memory (q8 KV, ~52 KB per token) lives in VRAM: whatever it grows is taken from the expert cache
cache_moe = 5000 - max(0, ctx_moe - 8192) * 1088 * 48 // 2**20
if moe and cache_moe < 1000:
    sys.exit("context too large for 12 GB of VRAM: use --ctx=65536 at most")
if moe:  # Qwen3-Coder 30B-A3B: experts of 36 layers in RAM + GPU expert cache (~132 tok/s with our own build, ~100 with the official one)
    # --moe-cache-mib 5500 reaches ~95 but at 5800 VRAM overflows (~11 tok/s): 5000 leaves margin. -lm none: no mmap (mmap gave 55-78 tok/s depending on the Windows cache)
    cmd = cmd[:1] + ["-m", ollama_blob("qwen3-coder:30b"), "-ngl", "99", "--n-cpu-moe", "36", "--moe-cache-mib", str(cache_moe), "-t", "8", "-lm", "none",
                     "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "-c", str(ctx_moe), "-np", "1", "--port", port, "--no-webui"]
    if not plain:  # speculates by copying from the text itself: +26 % when editing code, same text
        cmd += ["--spec-type", "ngram-mod"]
elif not plain:
    cmd += ["-md", ollama_blob("qwen2.5-coder:0.5b"), "-ngld", "99",
            "--spec-type", "draft-simple", "--spec-draft-n-max", "16", "--spec-draft-n-min", "1",
            "--spec-draft-p-min", "0.5"]
sys.exit(subprocess.call(cmd))
