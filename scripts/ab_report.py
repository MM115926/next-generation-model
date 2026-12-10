"""Informe A/B: base contra full, por conjunto (dev/holdout) y lenguaje, con prueba de signos exacta.

Uso: python -I scripts/ab_report.py [base.json full.json]
Cuenta solo tareas emparejadas. La prueba de signos mira únicamente los desacuerdos (base falla/full pasa
frente a base pasa/full falla); p bilateral exacta. Con pocos desacuerdos casi nada sale significativo,
y eso es información: no se puede afirmar mejora con n pequeño.
"""
import json
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import langs  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SET = {t["id"]: t["set"] for t in langs.TASKS}


def sign_p(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n)


def load(p):
    return {(r["lang"], r["task"]): r for r in json.load(open(p, encoding="utf-8"))["filas"]}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    bp, fp = (sys.argv[1:3] + [None, None])[:2] if len(sys.argv) > 2 else (ROOT / "docs" / "ab_base.json", ROOT / "docs" / "ab_full.json")
    base, full = load(bp), load(fp)
    keys = sorted(set(base) & set(full))
    for label, flt in (("dev", lambda k: SET[k[1]] == "dev"), ("holdout", lambda k: SET[k[1]] == "holdout"), ("holdout2 (fresco)", lambda k: SET[k[1]] == "holdout2"), ("todo", lambda k: True)):
        ks = [k for k in keys if flt(k)]
        if not ks:
            continue
        gain = sum((not base[k]["ok"]) and full[k]["ok"] for k in ks)
        loss = sum(base[k]["ok"] and not full[k]["ok"] for k in ks)
        nb, nf = sum(base[k]["ok"] for k in ks), sum(full[k]["ok"] for k in ks)
        print(f"== {label}: base {nb}/{len(ks)} ({nb / len(ks):.0%})  full {nf}/{len(ks)} ({nf / len(ks):.0%})  | ganadas {gain}  perdidas {loss}  p(signos)={sign_p(gain, loss):.3f}")
        for lang in langs.LANGS:
            lk = [k for k in ks if k[0] == lang]
            if lk:
                print(f"   {lang:10} base {sum(base[k]['ok'] for k in lk):2}/{len(lk):2}   full {sum(full[k]['ok'] for k in lk):2}/{len(lk):2}")
    print("\nfallos restantes en full:")
    for k in keys:
        if not full[k]["ok"]:
            print(f"   {k[0]:10} {k[1]:16} [{SET[k[1]]}] {full[k]['state']} pasos={full[k]['steps']}")
