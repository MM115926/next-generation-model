"""Mide tok/s de llama-server con distintas configuraciones de decodificación especulativa.

Uso: python scripts/bench_llama.py [config ...]   (sin argumentos: todas)
Arranca un llama-server por configuración, lanza PROMPTS con temperatura 0 y
muestrea potencia/temperatura de la GPU con nvidia-smi mientras genera.
"""
import json
import pathlib
import subprocess
import sys
import threading
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SERVER = ROOT / "tools" / "llama" / "llama-server.exe"
BLOBS = pathlib.Path.home() / ".ollama" / "models" / "blobs"
PORT = 8089
KEYS_SHOWN = []
HOST = "localhost"

def ollama_blob(tag):
    """Ruta del GGUF de un modelo de Ollama (los blobs de Ollama son GGUF)."""
    name, _, ver = tag.partition(":")
    for m in (pathlib.Path.home() / ".ollama" / "models" / "manifests").rglob(ver):
        if m.parent.name == name:
            for layer in json.loads(m.read_text())["layers"]:
                if layer["mediaType"].endswith("model"):
                    return str(BLOBS / layer["digest"].replace(":", "-"))
    raise FileNotFoundError(tag)


def blob(key):
    return ollama_blob({"q7": "qwen2.5-coder:7b", "q05": "qwen2.5-coder:0.5b", "q15": "qwen2.5-coder:1.5b"}[key])


BASE = ["-m", blob("q7"), "-ngl", "99", "-c", "8192", "-np", "1", "--port", str(PORT), "--no-webui"]
DRAFT_P5 = ["-md", blob("q05"), "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-max", "16", "--spec-draft-n-min", "1", "--spec-draft-p-min", "0.5"]
def moe(n_cpu, ctx=8192, extra=()):
    """Qwen3-Coder 30B-A3B: atención y capas densas en GPU; los expertos de las primeras n_cpu capas, en RAM."""
    return ["-m", ollama_blob("qwen3-coder:30b"), "-ngl", "99", "--n-cpu-moe", str(n_cpu), "-c", str(ctx), "-np", "1", "--port", str(PORT), "--no-webui", *extra]


CONFIGS = {
    "moe-cpu48": moe(48),
    "moe-cpu30": moe(30),
    "moe-cpu24": moe(24),
    "moe-cpu18": moe(18),
    "base": BASE,
    "draft05-n8": BASE + ["-md", blob("q05"), "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-max", "8", "--spec-draft-n-min", "1"],
    "draft05-n16": BASE + ["-md", blob("q05"), "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-max", "16", "--spec-draft-n-min", "1"],
    "draft15-n16": BASE + ["-md", blob("q15"), "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-max", "16", "--spec-draft-n-min", "1"],
    "draft05-n16-p5": BASE + ["-md", blob("q05"), "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-max", "16", "--spec-draft-n-min", "1", "--spec-draft-p-min", "0.5"],
    "draft05-n32": BASE + ["-md", blob("q05"), "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-max", "32", "--spec-draft-n-min", "1"],
    "ngram-mod": BASE + ["--spec-type", "ngram-mod"],
    # contexto largo: KV cuantizada (necesita flash attention) para meter más contexto en los mismos 12 GB
    "ctx20k-f16": BASE[:4] + ["-c", "20480"] + BASE[6:] + DRAFT_P5,
    "ctx32k-f16": BASE[:4] + ["-c", "32768"] + BASE[6:] + DRAFT_P5,
    "ctx32k-q8": BASE[:4] + ["-c", "32768"] + BASE[6:] + DRAFT_P5 + ["-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0"],
    "ctx32k-q4": BASE[:4] + ["-c", "32768"] + BASE[6:] + DRAFT_P5 + ["-fa", "on", "-ctk", "q4_0", "-ctv", "q4_0"],
    "ctx64k-q8": BASE[:4] + ["-c", "65536"] + BASE[6:] + DRAFT_P5 + ["-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0"],
    "ngram-map-k": BASE + ["--spec-type", "ngram-map-k"],
}

PROMPTS = [
    "Escribe en Python una clase LRUCache con get y put en O(1), con tipos y docstrings. Solo codigo.",
    "Escribe en Python un parser de CSV en streaming que agrupa por columna y devuelve el top 10. Solo codigo.",
    "Escribe en Rust una funcion que invierte las palabras de una cadena sin reservar memoria extra innecesaria, con tests. Solo codigo.",
]


def post(path, payload, timeout=300):
    req = urllib.request.Request(
        f"http://{HOST}:{PORT}{path}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def wait_ready(proc, logpath, secs=900):
    end = time.time() + secs
    while time.time() < end and "listening" not in logpath.read_text(errors="ignore"):
        if proc.poll() is not None:
            raise RuntimeError("llama-server terminó antes de estar listo")
        time.sleep(1)
    while time.time() < end:
        if proc.poll() is not None:
            raise RuntimeError("llama-server terminó antes de estar listo")
        try:
            with urllib.request.urlopen(f"http://{HOST}:{PORT}/health", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(1)
    raise TimeoutError("llama-server no arrancó")


def gpu_sampler(stop, out):
    while not stop.is_set():
        try:
            line = subprocess.run(
                ["nvidia-smi", "--query-gpu=power.draw,temperature.gpu,utilization.gpu", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5,
            ).stdout.strip()
            w, t, u = (float(x) for x in line.split(","))
            out.append((w, t, u))
        except Exception:
            pass
        time.sleep(0.5)


def run_config(name, args):
    logpath = ROOT / "tools" / f"server_{name}.log"
    log = open(logpath, "w")
    proc = subprocess.Popen([str(SERVER)] + args, stdout=log, stderr=subprocess.STDOUT)
    try:
        wait_ready(proc, logpath)
        post("/completion", {"prompt": "hola", "n_predict": 8, "temperature": 0})  # calentamiento
        vram = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.strip()
        samples, stop = [], threading.Event()
        th = threading.Thread(target=gpu_sampler, args=(stop, samples), daemon=True)
        th.start()
        rates, drafted, accepted = [], 0, 0
        for p in PROMPTS:
            r = post("/completion", {"prompt": p, "n_predict": 400, "temperature": 0, "cache_prompt": False})
            t = r["timings"]
            if not KEYS_SHOWN:
                print("timings:", sorted(t), flush=True); KEYS_SHOWN.append(1)
            rates.append(t["predicted_per_second"])
            drafted += t.get("draft_n", 0)
            accepted += t.get("draft_n_accepted", 0)
        stop.set()
        th.join()
        long_info = None
        ctx = int(args[args.index("-c") + 1])
        if ctx > 8192:  # relleno de ~70 % del contexto con una pregunta al final sobre un dato del principio
            filler = "El valor secreto es 48213. " + "def f(x):\n    return x * 2 + 1\n" * int(ctx * 0.7 / 14)
            t0 = time.time()
            r = post("/completion", {"prompt": filler + "\nPregunta: cual es el valor secreto? Respuesta:", "n_predict": 24, "temperature": 0, "cache_prompt": False}, timeout=900)
            long_info = {"prompt_tokens": r["timings"]["prompt_n"], "prefill_tok_s": round(r["timings"]["prompt_per_second"]), "gen_tok_s": round(r["timings"]["predicted_per_second"], 1),
                         "recupera_dato": "48213" in r.get("content", ""), "seg": round(time.time() - t0, 1)}
        busy = [s for s in samples if s[2] > 40] or samples
        return {
            "config": name,
            "tok_s": [round(x, 1) for x in rates],
            "tok_s_media": round(sum(rates) / len(rates), 1),
            "aceptacion": round(accepted / drafted, 2) if drafted else None,
            "W_media": round(sum(s[0] for s in busy) / len(busy), 1) if busy else None,
            "W_max": max((s[0] for s in samples), default=None),
            "T_max": max((s[1] for s in samples), default=None),
            "vram_mb_tras_cargar": int(vram) if vram.isdigit() else vram,
            "contexto_largo": long_info,
        }
    finally:
        proc.terminate()
        try:
            proc.wait(15)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()


if __name__ == "__main__":
    names = sys.argv[1:] or list(CONFIGS)
    results = []
    for n in names:
        try:
            res = run_config(n, CONFIGS[n])
        except Exception as e:
            res = {"config": n, "error": repr(e)}
        print(json.dumps(res, ensure_ascii=False), flush=True)
        results.append(res)
    out = ROOT / "docs" / "bench_llama.json"
    old = {r["config"]: r for r in json.loads(out.read_text(encoding="utf-8"))} if out.exists() else {}
    old.update({r["config"]: r for r in results})  # fusiona: una ejecución parcial no borra las demás
    out.write_text(json.dumps(list(old.values()), indent=2, ensure_ascii=False), encoding="utf-8")
