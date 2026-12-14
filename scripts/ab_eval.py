"""Multi-language A/B test: bare model (base) against the model with improvements (full).

base: one generation, no docs, no execution, server without drafter.
full: docs (SEARCH filtered by language) + execution of the visible examples with error
            feedback + server with drafter. Hidden tests score both and are never shown.
Uso: python -I scripts/ab_eval.py --cond base|full [--port N] [--langs a b] [--limit N] [--out FILE]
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
    "python": "Module-level function with that name; no input() and no test code.",
    "javascript": "Global function with that name; no module.exports, no reading stdin, no test code.",
    "rust": "Free function with that exact signature (you may add helper functions); no fn main and no tests.",
    "csharp": "Everything inside `public static class Solution` with that static method (you may add helpers); add the necessary `using` directives (e.g. `using Godot;` if you use Vector2/Mathf); no Main.",
    "gdscript": "Script that starts with `extends RefCounted`, with that `static func` (you may add helper `static func`s); no class_name and no loose code.",
}


def prompt_for(lang, task):
    ex = "\n".join(f"  {task['id']}({', '.join(json.dumps(a) for a in args)}) -> {expected_text(task, args)}" for args in task["vis"])
    return (f"Language: {lang}\nTask: {task['desc']}\nExact signature: {task['sig'][lang]}\nExamples:\n{ex}\n\n"
            f"Deliver ONLY the complete code in a single ```{langs.FENCE[lang]} block. {RULES[lang]}")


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
SYSTEM_BASE = "You are an expert programmer. You reply with code only."
SYSTEM_FULL = """You are an expert programmer. You deliver the complete solution in a single code block.
Your code is run against the visible examples; if it fails you receive the error and, when available, hints from the OFFICIAL documentation of the language.
Those hints take priority over your memory: if they say a member does not exist, use one of the real ones they list."""


def propose_inputs(llm, lang, task):
    """The model proposes VALID edge cases according to the task; those that do not respect the types are discarded."""
    sample = json.dumps(task["vis"][0])
    msg = (f"Task: {task['desc']}\nSignature: {task['sig'][lang]}\n\nReturn ONLY a JSON: a list of 8 test calls. Each call is the list of arguments "
           f"in order (same format as {sample}). Include edge cases that are valid according to the task (empty, negative, repeated, large) and do not repeat.")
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
    """Execution-based voting: k extra candidates at high temperature; the behaviour shared by most candidates wins."""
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
    """Generate, run the visible examples, and repair with the error + documentation hints + higher temperature."""
    msgs = [{"role": "system", "content": SYSTEM_FULL + ("\n\n" + cards.card(lang) if cards.card(lang) else "")}, {"role": "user", "content": prompt_for(lang, task)}]
    code, prev, trace = "", None, []
    for step in range(1, max_steps + 1):
        reply = llm.chat(msgs, temperature=min(0.25 * (step - 1), 0.75))
        msgs.append({"role": "assistant", "content": reply})
        if "```" not in reply:
            msgs.append({"role": "user", "content": "Reply with a code block containing the complete solution."})
            trace.append("no_block")
            continue
        code = extract(reply, lang)
        ok, fails, state, out = langs.evaluate(lang, task, code, "vis")
        trace.append("ok" if ok else state)
        if ok:
            break
        hint = grounding.hint(lang, code, out)
        # if it does not compile or does not run, what helps is the compiler error, not a per-case "no output"
        detail = out[-1400:] if state in ("compile_error", "timeout", "runtime_error") or not fails else "\n".join(fails)
        msg = f"It does not pass ({state}):\n{detail}\n"
        if hint:
            msg += f"\nHints from the official documentation:\n{hint}\n"
        if code == prev:
            msg += "\nYour code is identical to the previous attempt; change the approach.\n"
        msgs.append({"role": "user", "content": msg + "\nFix it and deliver the complete block."})
        prev, last_msg = code, msg
    meta = {"steps": step, "searches": 0, "trace": trace, "last_feedback": locals().get("last_msg", "")}
    if MBR and trace and trace[-1] == "ok":  # only vote if the candidate already passes the visible examples
        code, info = vote(llm, lang, task, code)
        meta["vote"] = info
    return code, meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond", choices=["base", "full"], required=True)
    ap.add_argument("--port", type=int, default=8089)
    ap.add_argument("--langs", nargs="*", default=list(langs.LANGS))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--mbr", action="store_true", help="execution-based voting among candidates")
    ap.add_argument("--set", choices=["dev", "holdout", "holdout2", "all"], default="dev")
    ap.add_argument("--workers", type=int, default=4, help="tasks in flight: the LLM serializes them, test execution overlaps")
    ap.add_argument("--only", nargs="*", help="only these tasks (lang:id), to retry failures")
    ap.add_argument("--out")
    a = ap.parse_args()
    MBR = a.mbr
    t0 = time.time()
    jobs = [(lang, task) for lang in a.langs for task in langs.tasks_for(lang, a.set)[: a.limit or None] if not a.only or f"{lang}:{task['id']}" in a.only]

    def job(lang, task):
        llm = LLM(a.port)
        code, meta = (solve_base if a.cond == "base" else solve_full)(llm, lang, task)
        ok, fails, state, _ = langs.evaluate(lang, task, code, "hid") if code else (False, [], "no_code", "")
        return dict(lang=lang, task=task["id"], ok=ok, state=state, fails=fails, code=code, **meta, tokens=llm.tokens, gen_s=round(llm.gen_s, 1))

    rows = []
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(job, l, t_): (l, t_["id"]) for l, t_ in jobs}
        for f in cf.as_completed(futs):
            r = f.result()
            rows.append(r)
            print(f"{a.cond:4} {r['lang']:10} {r['task']:16} {'PASS' if r['ok'] else 'FAIL ' + r['state']:18} steps={r['steps']} tok={r['tokens']}", flush=True)
    order = {l: i for i, l in enumerate(langs.LANGS)}
    rows.sort(key=lambda r: (order[r["lang"]], r["task"]))
    llm = type("T", (), {"tokens": sum(r["tokens"] for r in rows), "gen_s": sum(r["gen_s"] for r in rows)})()
    summ = {}
    for r in rows:
        s = summ.setdefault(r["lang"], [0, 0])
        s[0] += r["ok"]
        s[1] += 1
    tot = sum(r["ok"] for r in rows)
    res = dict(cond=a.cond, total=f"{tot}/{len(rows)}", by_language={k: f"{v[0]}/{v[1]}" for k, v in summ.items()},
               tokens=llm.tokens, workers=a.workers, wall_s=round(time.time() - t0))
    print(json.dumps(res, ensure_ascii=False))
    out = pathlib.Path(a.out) if a.out else ROOT / "docs" / f"ab_{a.cond}.json"
    out.write_text(json.dumps({"summary": res, "rows": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
