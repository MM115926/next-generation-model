"""Arranca llama-server con la mejor configuración medida (7B Q4 + drafter 0,5B, p-min 0.5).

Uso: python -I scripts/serve.py [puerto] [--plain]    API compatible con OpenAI en /v1
--plain: solo el 7B, sin drafter (condición "sin mejoras" de la prueba A/B).
"""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
BLOBS = pathlib.Path.home() / ".ollama" / "models" / "blobs"


def ollama_blob(tag):
    """Ruta del GGUF de un modelo de Ollama (los blobs de Ollama son GGUF)."""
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
cmd = [
    str(ROOT / "tools" / "llama" / "llama-server.exe"),
    "-m", ollama_blob("qwen2.5-coder:7b"), "-ngl", "99", "-c", "20480", "-np", "1",
    "--port", port, "--no-webui",
]
if moe:  # Qwen3-Coder 30B-A3B: expertos de 36 capas en RAM + caché de expertos en GPU (~93 tok/s medidos; ver docs/bench_moe_tune.json)
    # --moe-cache-mib 5500 llega a ~95 pero con 5800 se desborda la VRAM (~11 tok/s): 5000 deja margen. -lm none: sin mmap (mmap daba 55-78 tok/s según la caché de Windows)
    cmd = cmd[:1] + ["-m", ollama_blob("qwen3-coder:30b"), "-ngl", "99", "--n-cpu-moe", "36", "--moe-cache-mib", "5000", "-t", "8", "-lm", "none",
                     "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "-c", "8192", "-np", "1", "--port", port, "--no-webui"]
elif not plain:
    cmd += ["-md", ollama_blob("qwen2.5-coder:0.5b"), "-ngld", "99",
            "--spec-type", "draft-simple", "--spec-draft-n-max", "16", "--spec-draft-n-min", "1",
            "--spec-draft-p-min", "0.5"]
sys.exit(subprocess.call(cmd))
