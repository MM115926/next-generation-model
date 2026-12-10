"""HumanEval pass@1 contra un llama-server en marcha: una pasada vs bucle de reparación.

Uso: python -I scripts/eval_humaneval.py [--limit N] [--rounds R]
- single: una generación greedy por problema.
- repair: hasta R rondas; se ejecutan los ejemplos `>>>` visibles del docstring y, si fallan
  o hay excepción, se devuelve el error al modelo. Los tests ocultos (`check`) solo puntúan
  al final, nunca se muestran al modelo.
"""
import argparse
import gzip
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = "http://localhost:8089/v1/chat/completions"
SYSTEM = "Eres un programador Python experto. Respondes solo con código."
ASK = "Completa esta función Python. Devuelve la función completa en un único bloque ```python.\n\n```python\n{prompt}```"


def chat(messages):
    body = {"messages": messages, "temperature": 0, "max_tokens": 900}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def extract_code(text):
    blocks = re.findall(r"```(?:python|py)?\n(.*?)```", text, re.S)
    return blocks[-1] if blocks else text


def build(prompt, code, entry):
    # el prompt aporta imports y funciones auxiliares; el bloque redefine la función pedida
    return prompt + "\n" + (code if f"def {entry}" in code else prompt + code) + "\n"


def run(program, timeout=10):
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / "p.py"
        f.write_text(program, encoding="utf-8")
        try:
            r = subprocess.run([sys.executable, "-I", str(f)], capture_output=True, text=True, timeout=timeout, cwd=d)
        except subprocess.TimeoutExpired:
            return False, "Timeout"
        return r.returncode == 0, (r.stderr or r.stdout)[-1500:]


def visible_checks(prompt, entry):
    """Ejemplos visibles del docstring como asserts: `>>> expr` + resultado, o `expr ➞/==/->/=> resultado`."""
    import ast
    lines, out = prompt.splitlines(), []

    def ok_expr(x):
        try:
            ast.parse(x, mode="eval")
            return True
        except SyntaxError:
            return False

    def literal(x):
        try:
            ast.literal_eval(x.strip())
            return True
        except (ValueError, SyntaxError, MemoryError):
            return False

    def literal_call(x):
        try:
            call = ast.parse(x, mode="eval").body
            return isinstance(call, ast.Call) and all(literal(ast.unparse(a)) for a in call.args + [k.value for k in call.keywords])
        except SyntaxError:
            return False

    for i, ln in enumerate(lines):
        m = re.match(r"\s*>>>\s*(.+)", ln)
        if m and entry in m.group(1) and i + 1 < len(lines):
            exp = lines[i + 1].strip()
            if exp and not exp.startswith(">>>") and not exp.startswith('"""') and literal_call(m.group(1)) and literal(exp):
                out.append(f"assert {m.group(1)} == ({exp}), {m.group(1)!r}")
            continue
        m = re.search(rf"({re.escape(entry)}\(.*\))\s*(?:➞|==|->|=>|➔|→|\bis\b|\breturns?\b|\bshould (?:return|be)\b|=)\s*(.+?)\s*\.?$", ln)
        if m and literal_call(m.group(1)) and literal(m.group(2).rstrip(".,;")):
            out.append(f"assert {m.group(1)} == ({m.group(2).rstrip('.,;')}), {m.group(1)!r}")
    return out


_VET = ROOT / "data" / "he_vetted.json"


def vetted_checks(task):
    """Errata de docstrings: descarta ejemplos visibles que contradicen la solución canónica.
    Solo lo usa el evaluador; el modelo nunca ve la solución canónica. Se cachea en disco."""
    cache = json.loads(_VET.read_text()) if _VET.exists() else {}
    if task["task_id"] not in cache:
        cache[task["task_id"]] = [c for c in visible_checks(task["prompt"], task["entry_point"])
                                  if run(task["prompt"] + task["canonical_solution"] + "\n" + c)[0]]
        _VET.write_text(json.dumps(cache))
    return cache[task["task_id"]]


def solve(task, rounds):
    entry, prompt = task["entry_point"], task["prompt"]
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": ASK.format(prompt=prompt)}]
    code = extract_code(chat(msgs))
    first = code
    vis = json.loads(_VET.read_text()).get(task["task_id"], []) if _VET.exists() else vetted_checks(task)
    for _ in range(rounds):
        ok, err = run(build(prompt, code, entry) + "\n".join(vis))
        if ok:
            break
        msgs += [{"role": "assistant", "content": f"```python\n{code}\n```"},
                 {"role": "user", "content": f"Falla al ejecutarla con estos ejemplos. Error:\n{err}\nCorrige la función y devuelve el bloque completo."}]
        code = extract_code(chat(msgs))
    return first, code


def hidden_pass(task, code):
    prog = build(task["prompt"], code, task["entry_point"]) + task["test"] + f"\ncheck({task['entry_point']})\n"
    return run(prog)[0]


if __name__ == "__main__":
    import concurrent.futures as cf

    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=164)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    tasks = [json.loads(l) for l in gzip.open(ROOT / "data" / "HumanEval.jsonl.gz", "rt", encoding="utf-8")][: a.limit]
    t0 = time.time()
    _VET.parent.mkdir(exist_ok=True)
    cache = {}
    if _VET.exists():
        cache = json.loads(_VET.read_text())
    todo = [t for t in tasks if t["task_id"] not in cache]
    if todo:  # precalcular en paralelo y escribir una sola vez
        def vet(t):
            return t["task_id"], [c for c in visible_checks(t["prompt"], t["entry_point"]) if run(t["prompt"] + t["canonical_solution"] + "\n" + c)[0]]
        with cf.ThreadPoolExecutor(a.workers * 2) as ex:
            cache.update(dict(ex.map(vet, todo)))
        _VET.write_text(json.dumps(cache))

    def one(t):
        try:
            first, final = solve(t, a.rounds)
            return {"id": t["task_id"], "single": hidden_pass(t, first), "repair": hidden_pass(t, final)}
        except Exception as e:
            return {"id": t["task_id"], "single": False, "repair": False, "error": repr(e)}

    rows = []
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(one, tasks), 1):
            rows.append(r)
            if i % 20 == 0 or i == len(tasks):
                print(f"{i}/{len(tasks)} single={sum(x['single'] for x in rows) / i:.3f} repair={sum(x['repair'] for x in rows) / i:.3f} t={time.time() - t0:.0f}s", flush=True)
    n = len(rows)
    res = {"n": n, "single": sum(r["single"] for r in rows) / n, "repair": sum(r["repair"] for r in rows) / n, "rounds": a.rounds, "segundos": round(time.time() - t0)}
    (ROOT / "docs" / "eval_humaneval_v2.json").write_text(json.dumps({"resumen": res, "filas": rows}, indent=1), encoding="utf-8")
    print(json.dumps(res))
