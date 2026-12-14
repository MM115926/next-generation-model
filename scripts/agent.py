"""Multi-language programming agent: local model + docs + verified execution.

Usage: python -I scripts/agent.py "task" [--lang python|javascript|rust|csharp|gdscript] [--steps 6]
Requires `python -I scripts/serve.py` to be running. Own text protocol (it does not depend on the
model's tool-calling template):
    - `SEARCH: <query>`  -> documentation fragments for the language (data/docs.sqlite)
    - code block         -> it is run (with its self-tests) and the output or error is returned
    - `FINAL`            -> ends; the result is the last block that ran without error
"""
import argparse
import json
import pathlib
import re
import sys
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cards  # noqa: E402
import grounding  # noqa: E402
import htmlcheck  # noqa: E402
import langs  # noqa: E402

URL = "http://localhost:{port}/v1/chat/completions"
HOW = {
    "python": "Complete single-file program; include `assert` statements that prove it works.",
    "javascript": "Complete Node.js program; include `assert` calls (require('assert')) that prove it works.",
    "rust": "Program with `fn main()` that runs `assert!`/`assert_eq!` proving it works; standard library only.",
    "csharp": "Program with top-level statements (no Main) that proves it works with checks and Console.WriteLine; throw an exception if anything fails. You may use `using Godot;` (Vector2, Mathf...).",
    "html": "A single HTML file (HTML + CSS + JS inside). It is loaded in a browser, used and checked against the exact requirements of the task.",
    "gdscript": "Script that starts with `extends SceneTree` and runs its checks in `func _init():`; if something fails it prints and calls `quit(1)`; when done it ALWAYS calls `quit(0)` (otherwise the process does not end).",
}
SYSTEM = """You are an expert programmer. Language: {lang}. {how}
You deliver the complete program in a single ```{fence} block; it is run and you receive the output or the error.
If the error comes with hints from the OFFICIAL documentation, they take priority over your memory: use the real members they list.
When it runs without error and fulfils the task, the work is done.

{card}"""


def chat(port, messages, temperature=0, max_tokens=1500):
    body = {"messages": messages, "temperature": temperature, "max_tokens": max_tokens}
    req = urllib.request.Request(URL.format(port=port), data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)["choices"][0]["message"]["content"]


TIMEOUT_HINT = {
    "gdscript": "The script did not finish: with `extends SceneTree` the code goes in `func _init():` (not `_ready`) and it must ALWAYS end with `quit(0)` (or `quit(1)` if a check fails; a failed `assert` does not kill the process).",
}


def agent(task, lang="python", steps=6, port=8089, log=print, spec=None):
    """Return {code, verified, steps, log}: verified = the last block ran without error."""
    fence = langs.FENCE.get(lang, lang)
    sysmsg = SYSTEM.format(lang=lang, how=HOW[lang], fence=fence, card=cards.card(lang))
    msgs = [{"role": "system", "content": sysmsg}, {"role": "user", "content": task}]
    good, last, prev, trace, first = None, None, None, [], None
    n = 0
    for n in range(1, steps + 1):
        reply = chat(port, msgs, min(0.25 * (n - 1), 0.75), 4000 if lang == "html" else 1500)
        msgs.append({"role": "assistant", "content": reply})
        blocks = re.findall(r"```[\w+-]*\n(.*?)```", reply, re.S)
        if not blocks:
            msgs.append({"role": "user", "content": "Reply with a code block containing the complete program."})
            trace.append(f"[{n}] no block")
            continue
        last = blocks[-1]
        first = first or last
        ok, out = htmlcheck.check(last, spec or task) if lang == "html" else langs.run_free(lang, last)
        trace.append(f"[{n}] {'ok' if ok else 'ERROR'}")
        log(trace[-1])
        if ok:
            good = last
            break
        hint = grounding.hint(lang, last, out)
        msg = f"Error:\n{out[-1400:]}\n"
        if "[timeout]" in out and lang in TIMEOUT_HINT:
            msg += f"\n{TIMEOUT_HINT[lang]}\n"
        if hint:
            msg += f"\nHints from the official documentation:\n{hint}\n"
        if last == prev:
            msg += "\nYour code is identical to the previous attempt; change the approach.\n"
        msgs.append({"role": "user", "content": msg + "\nFix it and deliver the complete block."})
        prev = last
    return {"code": good or last or "", "verified": good is not None, "steps": n, "log": trace, "first": first or ""}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("task")
    ap.add_argument("--lang", default="python", choices=list(langs.LANGS) + ["html"])
    ap.add_argument("--steps", type=int, default=6)
    ap.add_argument("--port", type=int, default=8089)
    a = ap.parse_args()
    r = agent(a.task, a.lang, a.steps, a.port)
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"\n=== {'VERIFIED' if r['verified'] else 'UNVERIFIED'} ===\n{r['code']}")
