"""Agente de programación multilenguaje: modelo local + docs + ejecución verificada.

Uso: python -I scripts/agent.py "tarea" [--lang python|javascript|rust|csharp|gdscript] [--steps 6]
Requiere `python -I scripts/serve.py` en marcha. Protocolo de texto propio (no depende de la
plantilla de tool-calling del modelo):
  - `SEARCH: <consulta>`  -> fragmentos de docs del lenguaje (data/docs.sqlite)
  - bloque de código      -> se ejecuta (con sus autotests) y se devuelve salida o error
  - `FINAL`               -> termina; el resultado es el último bloque que ejecutó sin error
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
    "python": "Programa completo en un fichero; incluye `assert` que demuestren que funciona.",
    "javascript": "Programa Node.js completo; incluye `assert` (require('assert')) que demuestren que funciona.",
    "rust": "Programa con `fn main()` que ejecute `assert!`/`assert_eq!` que demuestren que funciona; solo librería estándar.",
    "csharp": "Programa con sentencias de nivel superior (sin Main) que demuestre con comprobaciones y Console.WriteLine que funciona; lanza una excepción si algo falla. Puedes usar `using Godot;` (Vector2, Mathf...).",
    "html": "Un único fichero HTML (HTML + CSS + JS dentro). Se carga en un navegador, se usa y se comprueba contra los requisitos exactos del enunciado.",
    "gdscript": "Script que empieza con `extends SceneTree` y hace sus comprobaciones en `func _init():`; si falla algo imprime y llama `quit(1)`; al terminar SIEMPRE llama `quit(0)` (si no, el proceso no termina).",
}
SYSTEM = """Eres un programador experto. Lenguaje: {lang}. {how}
Entregas el programa completo en un único bloque ```{fence}; se ejecuta y recibes la salida o el error.
Si el error trae pistas de la documentación OFICIAL, tienen prioridad sobre tu memoria: usa los miembros reales que listan.
Cuando se ejecute sin error y cumpla la tarea, el trabajo termina.

{card}"""


def chat(port, messages, temperature=0, max_tokens=1500):
    body = {"messages": messages, "temperature": temperature, "max_tokens": max_tokens}
    req = urllib.request.Request(URL.format(port=port), data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)["choices"][0]["message"]["content"]


TIMEOUT_HINT = {
    "gdscript": "El script no terminó: en `extends SceneTree` el código va en `func _init():` (no `_ready`) y debe acabar SIEMPRE con `quit(0)` (o `quit(1)` si falla una comprobación; un `assert` fallido no mata el proceso).",
}


def agent(task, lang="python", steps=6, port=8089, log=print, spec=None):
    """Devuelve {code, verified, steps, log}: verified = el último bloque ejecutó sin error."""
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
            msgs.append({"role": "user", "content": "Responde con un bloque de código con el programa completo."})
            trace.append(f"[{n}] sin bloque")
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
            msg += f"\nPistas de la documentación oficial:\n{hint}\n"
        if last == prev:
            msg += "\nTu código es idéntico al intento anterior; cambia el enfoque.\n"
        msgs.append({"role": "user", "content": msg + "\nCorrige y entrega el bloque completo."})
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
    print(f"\n=== {'VERIFICADO' if r['verified'] else 'SIN VERIFICAR'} ===\n{r['code']}")
