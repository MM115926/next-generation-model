"""Prueba A/B multilenguaje: modelo pelado (base) contra modelo con mejoras (full).

base: una generación, sin docs, sin ejecución, servidor sin drafter.
full: docs (SEARCH filtrado por lenguaje) + ejecución de los ejemplos visibles con realimentación
      de errores + servidor con drafter. Los tests ocultos puntúan ambos y nunca se muestran.
Uso: python -I scripts/ab_eval.py --cond base|full [--port N] [--langs a b] [--limit N] [--out FICHERO]
"""
import argparse
import concurrent.futures as cf
import json
import pathlib
import re
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cards  # noqa: E402
import docs_mcp  # noqa: E402
import grounding  # noqa: E402
import langs  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
RULES = {
    "python": "Función de módulo con ese nombre; sin input() ni código de prueba.",
    "javascript": "Función global con ese nombre; sin module.exports, sin leer stdin, sin código de prueba.",
    "rust": "Función libre con esa firma exacta (puedes añadir funciones auxiliares); sin fn main ni tests.",
    "csharp": "Todo dentro de `public static class Solution` con ese método estático (puedes añadir auxiliares); añade los `using` necesarios (p. ej. `using Godot;` si usas Vector2/Mathf); sin Main.",
    "gdscript": "Script que empieza con `extends RefCounted`, con esa `static func` (puedes añadir `static func` auxiliares); sin class_name ni código suelto.",
}


def prompt_for(lang, task):
    ex = "\n".join(f"  {task['id']}({', '.join(json.dumps(a) for a in args)}) -> {expected_text(task, args)}" for args in task["vis"])
    return (f"Lenguaje: {lang}\nTarea: {task['desc']}\nFirma exacta: {task['sig'][lang]}\nEjemplos:\n{ex}\n\n"
            f"Entrega SOLO el código completo en un único bloque ```{langs.FENCE[lang]}. {RULES[lang]}")


def expected_text(task, args):
    return langs.expected(task, args)[2:]


class LLM:
    def __init__(self, port):
        self.url = f"http://localhost:{port}/v1/chat/completions"
        self.tokens = 0
        self.gen_s = 0.0

    def chat(self, messages, temperature=0):
        body = {"messages": messages, "temperature": temperature, "max_tokens": 1100}
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=600) as r:
            d = json.load(r)
        self.gen_s += time.time() - t0
        self.tokens += d.get("usage", {}).get("completion_tokens", 0)
        return d["choices"][0]["message"]["content"]


def extract(text, lang):
    blocks = re.findall(r"```([\w+-]*)\n(.*?)```", text, re.S)
    pref = [b for t, b in blocks if t.lower() in {langs.FENCE[lang], {"csharp": "cs", "javascript": "js", "gdscript": "gd", "python": "py", "rust": "rs"}[lang]}]
    pick = pref or [b for _, b in blocks]
    return pick[-1] if pick else text


MBR = False
SYSTEM_BASE = "Eres un programador experto. Respondes solo con código."
SYSTEM_FULL = """Eres un programador experto. Entregas la solución completa en un único bloque de código.
Tu código se ejecuta contra los ejemplos visibles; si falla recibes el error y, cuando existen, pistas de la documentación OFICIAL del lenguaje.
Esas pistas tienen prioridad sobre tu memoria: si dicen que un miembro no existe, usa uno de los reales que listan."""


def propose_inputs(llm, lang, task):
    """El modelo propone casos límite VÁLIDOS según el enunciado; se descartan los que no respetan los tipos."""
    sample = json.dumps(task["vis"][0])
    msg = (f"Tarea: {task['desc']}\nFirma: {task['sig'][lang]}\n\nDevuelve SOLO un JSON: lista de 8 llamadas de prueba. Cada llamada es la lista de argumentos "
           f"en orden (formato como {sample}). Incluye casos límite válidos según el enunciado (vacíos, negativos, repetidos, grandes) y no repitas.")
    try:
        txt = llm.chat([{"role": "user", "content": msg}])
        m = re.search(r"\[.*\]", txt, re.S)
        cand = json.loads(m.group(0)) if m else []
    except Exception:
        return []
    seen, out = {json.dumps(c) for c in task["vis"]}, []
    for c in cand:
        if isinstance(c, list) and len(c) == len(task["types"]) and all(langs.conforms(ty, v) for ty, v in zip(task["types"], c)) and json.dumps(c) not in seen:
            seen.add(json.dumps(c))
            out.append(c)
    return out[:8]


def vote(llm, lang, task, first_code, k=3):
    """Votación por ejecución: k candidatas extra a temperatura alta; gana el comportamiento que más candidatas comparten."""
    probes = propose_inputs(llm, lang, task)
    cases = task["vis"] + probes
    msgs = [{"role": "system", "content": SYSTEM_FULL + ("\n\n" + cards.card(lang) if cards.card(lang) else "")}, {"role": "user", "content": prompt_for(lang, task)}]
    cands = [first_code]
    for i in range(k):
        try:
            c = extract(llm.chat(msgs, temperature=0.6), lang)
        except Exception:
            continue
        if c and c not in cands:
            cands.append(c)
    if len(cands) < 2 or not probes:
        return first_code, {"voted": False, "cands": len(cands), "probes": len(probes)}
    results = []
    with cf.ThreadPoolExecutor(min(4, len(cands))) as ex:
        results = list(ex.map(lambda c: langs.outputs(lang, task, c, cases), cands))
    groups = {}
    for i, r in enumerate(results):
        if r is not None and all(a == b for a, b in zip(r[: len(task["vis"])], [langs._norm(langs.expected(task, a)) for a in task["vis"]])):
            groups.setdefault(tuple(r), []).append(i)
    if not groups:
        return first_code, {"voted": False, "cands": len(cands), "probes": len(probes)}
    best = max(groups.values(), key=lambda idx: (len(idx), -idx[0]))
    return cands[best[0]], {"voted": True, "cands": len(cands), "probes": len(probes), "groups": sorted(len(g) for g in groups.values()), "chosen_first": best[0] == 0}


def solve_base(llm, lang, task):
    msgs = [{"role": "system", "content": SYSTEM_BASE}, {"role": "user", "content": prompt_for(lang, task)}]
    return extract(llm.chat(msgs), lang), {"steps": 1, "searches": 0}


def solve_full(llm, lang, task, max_steps=5):
    """Generar, ejecutar ejemplos visibles, y reparar con el error + pistas de documentación + más temperatura."""
    msgs = [{"role": "system", "content": SYSTEM_FULL + ("\n\n" + cards.card(lang) if cards.card(lang) else "")}, {"role": "user", "content": prompt_for(lang, task)}]
    code, prev, trace = "", None, []
    for step in range(1, max_steps + 1):
        reply = llm.chat(msgs, temperature=min(0.25 * (step - 1), 0.75))
        msgs.append({"role": "assistant", "content": reply})
        if "```" not in reply:
            msgs.append({"role": "user", "content": "Responde con un bloque de código con la solución completa."})
            trace.append("sin_bloque")
            continue
        code = extract(reply, lang)
        ok, fails, state, out = langs.evaluate(lang, task, code, "vis")
        trace.append("ok" if ok else state)
        if ok:
            break
        hint = grounding.hint(lang, code, out)
        # si no compila o no se ejecuta, lo útil es el error del compilador, no "sin salida" por caso
        detail = out[-1400:] if state in ("compile_error", "timeout", "runtime_error") or not fails else "\n".join(fails)
        msg = f"No pasa ({state}):\n{detail}\n"
        if hint:
            msg += f"\nPistas de la documentación oficial:\n{hint}\n"
        if code == prev:
            msg += "\nTu código es idéntico al intento anterior; cambia el enfoque.\n"
        msgs.append({"role": "user", "content": msg + "\nCorrige y entrega el bloque completo."})
        prev, last_msg = code, msg
    meta = {"steps": step, "searches": 0, "trace": trace, "last_feedback": locals().get("last_msg", "")}
    if MBR and trace and trace[-1] == "ok":  # solo se vota si la candidata ya pasa los ejemplos visibles
        code, info = vote(llm, lang, task, code)
        meta["vote"] = info
    return code, meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond", choices=["base", "full"], required=True)
    ap.add_argument("--port", type=int, default=8089)
    ap.add_argument("--langs", nargs="*", default=list(langs.LANGS))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--mbr", action="store_true", help="votación por ejecución entre candidatas")
    ap.add_argument("--set", choices=["dev", "holdout", "holdout2", "all"], default="dev")
    ap.add_argument("--workers", type=int, default=4, help="tareas en vuelo: el LLM las serializa, la ejecución de tests se solapa")
    ap.add_argument("--only", nargs="*", help="solo estas tareas (lang:id), para reintentar fallos")
    ap.add_argument("--out")
    a = ap.parse_args()
    MBR = a.mbr
    t0 = time.time()
    jobs = [(lang, task) for lang in a.langs for task in langs.tasks_for(lang, a.set)[: a.limit or None] if not a.only or f"{lang}:{task['id']}" in a.only]

    def job(lang, task):
        llm = LLM(a.port)
        code, meta = (solve_base if a.cond == "base" else solve_full)(llm, lang, task)
        ok, fails, state, _ = langs.evaluate(lang, task, code, "hid") if code else (False, [], "sin_codigo", "")
        return dict(lang=lang, task=task["id"], ok=ok, state=state, fails=fails, code=code, **meta, tokens=llm.tokens, gen_s=round(llm.gen_s, 1))

    rows = []
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(job, l, t_): (l, t_["id"]) for l, t_ in jobs}
        for f in cf.as_completed(futs):
            r = f.result()
            rows.append(r)
            print(f"{a.cond:4} {r['lang']:10} {r['task']:16} {'PASA' if r['ok'] else 'FALLA ' + r['state']:18} pasos={r['steps']} tok={r['tokens']}", flush=True)
    order = {l: i for i, l in enumerate(langs.LANGS)}
    rows.sort(key=lambda r: (order[r["lang"]], r["task"]))
    llm = type("T", (), {"tokens": sum(r["tokens"] for r in rows), "gen_s": sum(r["gen_s"] for r in rows)})()
    summ = {}
    for r in rows:
        s = summ.setdefault(r["lang"], [0, 0])
        s[0] += r["ok"]
        s[1] += 1
    tot = sum(r["ok"] for r in rows)
    res = dict(cond=a.cond, total=f"{tot}/{len(rows)}", por_lenguaje={k: f"{v[0]}/{v[1]}" for k, v in summ.items()},
               tokens=llm.tokens, workers=a.workers, wall_s=round(time.time() - t0))
    print(json.dumps(res, ensure_ascii=False))
    out = pathlib.Path(a.out) if a.out else ROOT / "docs" / f"ab_{a.cond}.json"
    out.write_text(json.dumps({"resumen": res, "filas": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
