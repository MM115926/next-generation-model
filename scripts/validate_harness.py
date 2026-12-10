"""Valida el arnés multilenguaje: las referencias deben pasar y una solución rota debe fallar.

Uso: python -I scripts/validate_harness.py [lenguaje ...]
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import langs  # noqa: E402
from ref_solutions import COVER, REF  # noqa: E402

BROKEN = {
    "python": "def fizzbuzz(n):\n    return []\n",
    "javascript": "function fizzbuzz(n){return []}\n",
    "rust": "fn fizzbuzz(n: i64) -> Vec<String> { vec![] }\n",
    "csharp": "public static class Solution { public static List<string> FizzBuzz(int n) => new List<string>(); }\n",
    "gdscript": "extends RefCounted\nstatic func fizzbuzz(n: int) -> Array:\n\treturn []\n",
}

if __name__ == "__main__":
    want = sys.argv[1:] or list(langs.LANGS)
    bad = 0
    for lang in want:
        by_id = {t["id"]: t for t in langs.TASKS}
        for tid in COVER[lang]:
            ok, fails, state, out = langs.evaluate(lang, by_id[tid], REF[lang])
            bad += not ok
            print(f"{lang:10} {tid:16} {'OK' if ok else 'FALLA ' + state}", flush=True)
            if not ok:
                print("   ", fails[:2], out[-300:].replace("\n", " | "), flush=True)
        ok, fails, state, out = langs.evaluate(lang, by_id["fizzbuzz"], BROKEN[lang])
        print(f"{lang:10} {'(rota debe fallar)':16} {'OK' if not ok else 'ERROR: pasó una solución rota'}", flush=True)
        bad += ok
    print("ARNÉS", "VÁLIDO" if not bad else f"CON {bad} PROBLEMAS")
    sys.exit(1 if bad else 0)
