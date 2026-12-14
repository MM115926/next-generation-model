"""Sweep llama-server configurations for the MoE (Qwen3-Coder 30B-A3B) measuring tok/s, CPU, VRAM and watts.

Usage: python -I scripts/bench_tune.py <group|config> [...]     (no arguments: list the groups)
Each configuration starts its own llama-server, sends 3 code prompts at temperature 0 and samples total CPU
(GetSystemTimes), GPU (nvidia-smi) and VRAM usage. Results accumulate in docs/bench_moe_tune.json.
"""
import ctypes
import json
import pathlib
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")
import bench_llama as b  # noqa: E402

ROOT, PORT = b.ROOT, b.PORT
MOE = b.ollama_blob("qwen3-coder:30b")
Q05 = b.ollama_blob("qwen2.5-coder:0.5b")
Q7 = b.ollama_blob("qwen2.5-coder:7b")
Q3S = b.ollama_blob("qwen3:0.6b")
OUT = ROOT / "docs" / "bench_moe_tune.json"


def moe(n=24, ctx=8192, extra=(), model=None):
    return ["-m", model or MOE, "-ngl", "99", "--n-cpu-moe", str(n), "-c", str(ctx), "-np", "1", "--port", str(PORT), "--no-webui", *extra]


DRAFT = ["-md", Q05, "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-min", "1", "--spec-draft-p-min", "0.5"]
KV8 = ["-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0"]
BEST = ["--moe-cache-mib", "5000", "-t", "8", "-lm", "none"] + KV8
GROUPS = {
    "base": {"base24": moe(24)},
    "threads": {f"t{t}": moe(24, extra=["-t", str(t)]) for t in (4, 6, 8, 10, 12, 16, 20)},
    "affinity": {
        "P8-mask": moe(24, extra=["-t", "8", "-C", "0xFF", "--cpu-strict", "1"]),
        "P8-mask-prio": moe(24, extra=["-t", "8", "-C", "0xFF", "--cpu-strict", "1", "--prio", "2"]),
        "t8-poll100": moe(24, extra=["-t", "8", "--poll", "100"]),
        "t8-poll0": moe(24, extra=["-t", "8", "--poll", "0"]),
        "t8-prio2": moe(24, extra=["-t", "8", "--prio", "2"]),
        "t8-nommap": moe(24, extra=["-t", "8", "--no-mmap"]),
    },
    "layers": {f"n{n}-kv8": moe(n, extra=KV8) for n in (24, 23, 22, 21, 20)},
    "speculative": {
        "draft05-n8": moe(25, extra=DRAFT + ["--spec-draft-n-max", "8"]),
        "draft05-n16": moe(25, extra=DRAFT + ["--spec-draft-n-max", "16"]),
        "ngram-mod": moe(24, extra=["--spec-type", "ngram-mod"]),
        "ngram-map-k": moe(24, extra=["--spec-type", "ngram-map-k"]),
        "ngram-simple": moe(24, extra=["--spec-type", "ngram-simple"]),
    },
    "cache": {
        **{f"cache{m}-n{n}": moe(n, extra=["--moe-cache-mib", str(m)] + KV8) for n, m in ((48, 6000), (36, 4000), (30, 2000), (24, 500))},
        "cache4000-n36-share5": moe(36, extra=["--moe-cache-mib", "4000", "--moe-cache-cpu-share", "0.5"] + KV8),
        "cache4000-n36-share1": moe(36, extra=["--moe-cache-mib", "4000", "--moe-cache-cpu-share", "1"] + KV8),
    },
    "cache2": {
        **{f"c{m}-n{n}-t{t}": moe(n, extra=["--moe-cache-mib", str(m), "-t", str(t)] + KV8) for n, m, t in ((30, 2000, 8), (30, 2000, 12), (28, 3000, 8), (26, 3500, 8), (32, 2000, 8), (30, 3000, 8), (34, 2500, 8), (36, 4000, 8))},
        "c2000-n30-t8-mlock": moe(30, extra=["--moe-cache-mib", "2000", "-t", "8", "-lm", "mmap+mlock"] + KV8),
        "c2000-n30-t8-nommap": moe(30, extra=["--moe-cache-mib", "2000", "-t", "8", "-lm", "none"] + KV8),
        "c2000-n30-t8-ub1024": moe(30, extra=["--moe-cache-mib", "2000", "-t", "8", "-ub", "1024"] + KV8),
        "c2000-n30-t8-ctx16k": moe(30, ctx=16384, extra=["--moe-cache-mib", "2000", "-t", "8"] + KV8),
    },
    "cache3": {
        **{f"d{m}-n{n}-t{t}": moe(n, extra=["--moe-cache-mib", str(m), "-t", str(t), "-lm", "none"] + KV8) for n, m, t in ((36, 5000, 8), (36, 5500, 8), (38, 5000, 8), (40, 5000, 8), (40, 5500, 8), (42, 5500, 8), (36, 4500, 8), (36, 4000, 6), (36, 4000, 10), (38, 4500, 8), (44, 5500, 8))},
        "d4000-n36-t8-r2": moe(36, extra=["--moe-cache-mib", "4000", "-t", "8", "-lm", "none"] + KV8),
    },
    "cache4": {
        **{f"e{m}-n{n}-t{t}": moe(n, extra=["--moe-cache-mib", str(m), "-t", str(t), "-lm", "none"] + KV8) for n, m, t in ((36, 5800, 8), (36, 6000, 8), (34, 6000, 8), (34, 6500, 8), (32, 6500, 8), (36, 5500, 6), (36, 5500, 10), (36, 5500, 12), (36, 5500, 16), (37, 5500, 8), (35, 5500, 8))},
        "e5500-n36-t8-q4kv": moe(36, extra=["--moe-cache-mib", "5500", "-t", "8", "-lm", "none", "-fa", "on", "-ctk", "q4_0", "-ctv", "q4_0"]),
        "e5500-n36-t8-ub512-b512": moe(36, extra=["--moe-cache-mib", "5500", "-t", "8", "-lm", "none", "-b", "512", "-ub", "512"] + KV8),
    },
    "seven": {  # the 7B fits entirely in VRAM: --n-cpu-moe and --moe-cache-mib do not apply
        "7b-base": ["-m", Q7, "-ngl", "99", "-c", "20480", "-np", "1", "--port", str(PORT), "--no-webui"],
        "7b-nommap": ["-m", Q7, "-ngl", "99", "-c", "20480", "-np", "1", "--port", str(PORT), "--no-webui", "-lm", "none"],
        "7b-fa-kv8": ["-m", Q7, "-ngl", "99", "-c", "20480", "-np", "1", "--port", str(PORT), "--no-webui", "-lm", "none"] + KV8,
        "7b-draft-n16": ["-m", Q7, "-ngl", "99", "-c", "20480", "-np", "1", "--port", str(PORT), "--no-webui", "-lm", "none", "-md", Q05, "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-max", "16", "--spec-draft-n-min", "1", "--spec-draft-p-min", "0.5"],
        "7b-draft-n24": ["-m", Q7, "-ngl", "99", "-c", "20480", "-np", "1", "--port", str(PORT), "--no-webui", "-lm", "none", "-md", Q05, "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-max", "24", "--spec-draft-n-min", "1", "--spec-draft-p-min", "0.6"],
        "7b-draft-kv8": ["-m", Q7, "-ngl", "99", "-c", "20480", "-np", "1", "--port", str(PORT), "--no-webui", "-lm", "none", "-md", Q05, "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-max", "16", "--spec-draft-n-min", "1", "--spec-draft-p-min", "0.5"] + KV8,
        "7b-ngram-mod": ["-m", Q7, "-ngl", "99", "-c", "20480", "-np", "1", "--port", str(PORT), "--no-webui", "-lm", "none", "--spec-type", "ngram-mod"],
        "7b-draft-ub1024": ["-m", Q7, "-ngl", "99", "-c", "20480", "-np", "1", "--port", str(PORT), "--no-webui", "-lm", "none", "-ub", "1024", "-md", Q05, "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-max", "16", "--spec-draft-n-min", "1", "--spec-draft-p-min", "0.5"],
    },
    "extra": {
        "x-base": moe(36, extra=BEST),
        "x-ot-exps-all36": ["-m", MOE, "-ngl", "99", "-c", "8192", "-np", "1", "--port", str(PORT), "--no-webui", "-ot", r"blk\.([0-9]|[12][0-9]|3[0-5])\.ffn_.*_exps=CPU"] + BEST[0:0] + ["--moe-cache-mib", "5000", "-t", "8", "-lm", "none"] + KV8,
        "x-ot-gateup-44": ["-m", MOE, "-ngl", "99", "-c", "8192", "-np", "1", "--port", str(PORT), "--no-webui", "-ot", r"blk\.([0-9]|[1-3][0-9]|4[0-3])\.ffn_(gate|up)_exps=CPU", "--moe-cache-mib", "5000", "-t", "8", "-lm", "none"] + KV8,
        "x-share01": moe(36, extra=["--moe-cache-mib", "5000", "--moe-cache-cpu-share", "0.1", "-t", "8", "-lm", "none"] + KV8),
        "x-share02": moe(36, extra=["--moe-cache-mib", "5000", "--moe-cache-cpu-share", "0.2", "-t", "8", "-lm", "none"] + KV8),
        "x-tb16": moe(36, extra=BEST + ["-tb", "16"]),
        "x-tb24": moe(36, extra=BEST + ["-tb", "24"]),
        "x-ub2048": moe(36, extra=BEST + ["-b", "4096", "-ub", "2048"]),
        "x-pmask": moe(36, extra=BEST + ["-C", "0xFF", "--cpu-strict", "1"]),
        "x-prio2": moe(36, extra=BEST + ["--prio", "2"]),
        "x-poll0": moe(36, extra=BEST + ["--poll", "0"]),
        "x-poll100": moe(36, extra=BEST + ["--poll", "100"]),
        "x-ngram-mod": moe(36, extra=BEST + ["--spec-type", "ngram-mod"]),
        "x-dflash2": moe(36, extra=BEST + ["--spec-type", "draft-dflash2"]),
        "x-draft05": moe(36, extra=BEST + DRAFT + ["--spec-draft-n-max", "8"]),
    },
    "specmoe": {  # drafter of the same family (compatible vocab) with the best MoE configuration
        **{f"sm-q3-n{n}-p{pm}": moe(36, extra=BEST + ["-md", Q3S, "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-max", str(n), "--spec-draft-n-min", "1", "--spec-draft-p-min", str(pm)]) for n, pm in ((4, 0.5), (8, 0.5), (16, 0.5), (8, 0.7), (16, 0.8))},
        "sm-q3-n8-n34": moe(34, extra=["--moe-cache-mib", "4500", "-t", "8", "-lm", "none"] + KV8 + ["-md", Q3S, "-ngld", "99", "--spec-type", "draft-simple", "--spec-draft-n-max", "8", "--spec-draft-n-min", "1", "--spec-draft-p-min", "0.5"]),
    },
    "kvf16": {
        "f16-c4600": moe(36, extra=["--moe-cache-mib", "4600", "-t", "8", "-lm", "none", "-fa", "on"]),
        "f16-c4300": moe(36, extra=["--moe-cache-mib", "4300", "-t", "8", "-lm", "none", "-fa", "on"]),
        "f16-c4900": moe(36, extra=["--moe-cache-mib", "4900", "-t", "8", "-lm", "none", "-fa", "on"]),
        "q8-ctl": moe(36, extra=BEST),
    },
    "cpumoe": {
        **{f"cm{m}": moe(48, extra=["--moe-cache-mib", str(m), "-t", "8", "-lm", "none"] + KV8) for m in (8000, 8800, 9400, 9800)},
        "cm9400-f16": moe(48, extra=["--moe-cache-mib", "9400", "-t", "8", "-lm", "none", "-fa", "on"]),
    },
    "batch": {
        "ub1024": moe(24, extra=["-ub", "1024", "-b", "2048"]),
        "ub256": moe(24, extra=["-ub", "256"]),
        "fa-on": moe(24, extra=["-fa", "on"]),
        "fa-off": moe(24, extra=["-fa", "off"]),
    },
}


class _FT(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]


def _times():
    i, k, u = _FT(), _FT(), _FT()
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
    f = lambda x: (x.hi << 32) | x.lo
    return f(i), f(k), f(u)


def sampler(stop, out):
    prev = _times()
    while not stop.is_set():
        time.sleep(0.5)
        cur = _times()
        idle, kern, user = (c - p for c, p in zip(cur, prev))
        tot = kern + user
        gpu = subprocess.run(["nvidia-smi", "--query-gpu=power.draw,utilization.gpu,memory.used,clocks.sm", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.strip().split(",")
        try:
            out.append((100.0 * (tot - idle) / tot if tot else 0.0, float(gpu[0]), float(gpu[1]), float(gpu[2]), float(gpu[3])))
        except ValueError:
            pass
        prev = cur


def run(name, args):
    log = ROOT / "tools" / f"tune_{name}.log"
    proc = subprocess.Popen([str(b.SERVER)] + args, stdout=open(log, "w"), stderr=subprocess.STDOUT, creationflags=0x08000000)
    try:
        b.wait_ready(proc, log, 900)
        b.post("/completion", {"prompt": "hello", "n_predict": 8, "temperature": 0}, 300)  # warm-up
        samples, stop = [], threading.Event()
        th = threading.Thread(target=sampler, args=(stop, samples), daemon=True)
        th.start()
        gen, pre, drafted, accepted = [], [], 0, 0
        for p in b.PROMPTS:
            r = b.post("/completion", {"prompt": p, "n_predict": 300, "temperature": 0, "cache_prompt": False}, 600)["timings"]
            gen.append(r["predicted_per_second"])
            pre.append(r["prompt_per_second"])
            drafted += r.get("draft_n", 0)
            accepted += r.get("draft_n_accepted", 0)
        stop.set()
        th.join()
        busy = [s for s in samples if s[2] > 5 or s[0] > 20] or samples
        return {"config": name, "tok_s": [round(x, 1) for x in gen], "tok_s_mean": round(sum(gen) / len(gen), 1), "prefill_tok_s": round(sum(pre) / len(pre)),
                "cpu_pct_mean": round(sum(s[0] for s in busy) / len(busy)), "cpu_pct_max": round(max(s[0] for s in busy)),
                "gpu_util_pct": round(sum(s[2] for s in busy) / len(busy)), "gpu_W": round(sum(s[1] for s in busy) / len(busy)),
                "vram_mb": round(max(s[3] for s in busy)), "gpu_MHz": round(sum(s[4] for s in busy) / len(busy)),
                "acceptance": round(accepted / drafted, 2) if drafted else None, "args": " ".join(a for a in args[2:] if not a.startswith("C:"))}
    finally:
        proc.terminate()
        try:
            proc.wait(20)
        except subprocess.TimeoutExpired:
            proc.kill()
        time.sleep(2)


def main():
    if len(sys.argv) < 2:
        print("groups:", {g: list(c) for g, c in GROUPS.items()})
        return
    wanted = []
    for a in sys.argv[1:]:
        wanted += list(GROUPS[a].items()) if a in GROUPS else [(a, next(c[a] for c in GROUPS.values() if a in c))]
    for name, args in wanted:
        try:
            res = run(name, args)
        except Exception as e:
            res = {"config": name, "error": repr(e)[:300]}
        print(json.dumps(res, ensure_ascii=False), flush=True)
        old = {r["config"]: r for r in json.loads(OUT.read_text(encoding="utf-8"))} if OUT.exists() else {}
        old[name] = res
        OUT.write_text(json.dumps(list(old.values()), indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
