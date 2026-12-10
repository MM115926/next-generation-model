"""Verificador de páginas HTML para el agente: carga la página en Chrome sin ventana, la usa un poco y
comprueba lo que el propio enunciado exige (ids, clases, atributos, título, colores, prohibiciones).

No conoce las pruebas de evaluación: todo sale del texto de la tarea. Devuelve (ok, informe).
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

CHROME = os.environ.get("NGM_CHROME") or shutil.which("chrome") or shutil.which("google-chrome") or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

PROBE = r"""<script id="__probe">
window.__errs = [];
window.addEventListener('error', e => window.__errs.push(String(e.message)));
window.addEventListener('unhandledrejection', e => window.__errs.push('promesa rechazada: ' + e.reason));
</script>"""

SMOKE = r"""<script id="__smoke">
window.addEventListener('load', () => setTimeout(() => {
  const CFG = __CFG__, need = CFG.need;
  const snap = () => document.body.innerText + '|' + [...document.querySelectorAll('*')].map(e => e.className).join(',');
  const live = () => CFG.live.map(i => (document.getElementById(i) || {}).textContent);
  const eff = [];
  const $$ = s => [...document.querySelectorAll(s)];
  const key = (el, t) => el.dispatchEvent(new KeyboardEvent(t, {key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true}));
  const out = {errs: window.__errs || [], title: document.title, missing: [], eff};
  for (const g of CFG.globals) { try { if (g.split('.').reduce((o, k) => o == null ? undefined : o[k], window) === undefined) out.missing.push({sel: g, why: 'la propiedad window.' + g + ' que pide el enunciado'}); } catch (e) { out.missing.push({sel: g, why: 'window.' + g}); } }
  try {
    const inp = $$('input[type=text], input:not([type]), textarea')[0];
    const btns = $$('button, input[type=button], input[type=submit]');
    const addBtn = btns.find(b => /a[ñn]ad|agreg|add|crear|nuev/i.test(b.textContent + b.value + b.id)) || btns[0];
    if (inp) {
      let a = snap(), l = live();
      inp.value = 'tarea uno'; addBtn && addBtn.click();
      if (snap() === a) eff.push('Escribir texto y pulsar el botón de añadir no cambia nada en la página: el botón no hace nada (¿falta su addEventListener?).');
      else if (live().some((x, i) => x === l[i])) eff.push('Tras añadir una tarea, un elemento que debe actualizarse en cada cambio (' + CFG.live.join(', ') + ') no cambia.');
      inp.value = 'tarea dos'; addBtn && addBtn.click();
      a = snap(); l = live();
      inp.value = 'tarea tres'; key(inp, 'keydown'); key(inp, 'keypress'); key(inp, 'keyup');
      if (CFG.enter && snap() === a) eff.push('Pulsar Enter en el campo de texto no cambia nada en la página.');
      else if (CFG.enter && live().some((x, i) => x === l[i])) eff.push('Tras añadir con Enter, un elemento que debe actualizarse en cada cambio (' + CFG.live.join(', ') + ') no cambia.');
    }
    const cbs = $$('input[type=checkbox]');
    if (cbs[0]) {
      const a = snap(), l = live();
      cbs[0].click();
      if (snap() === a) eff.push('Marcar una casilla no cambia nada en la página (ni clase ni contador).');
      else if (live().some((x, i) => x === l[i])) eff.push('Al marcar una casilla, un elemento que debe actualizarse en cada cambio (' + CFG.live.join(', ') + ') no cambia.');
    }
    cbs.slice(1, 2).forEach(c => c.click());
    $$('[data-filtro], [data-filter], [data-tab]').forEach(b => b.click());
  } catch (e) { out.errs.push('durante la prueba de uso: ' + e.message); }
  for (const n of need) { try { if (!document.querySelector(n.sel)) out.missing.push(n); } catch (e) { out.missing.push(n); } }
  const finish = () => { const pre = document.createElement('pre'); pre.id = '__chk'; pre.style.display = 'none'; pre.textContent = JSON.stringify(out); document.body.appendChild(pre); };
  const cv = document.querySelector('canvas');
  if (cv && CFG.keys) {
    let before = ''; try { before = cv.toDataURL(); } catch (e) {}
    const kd = k => { const o = {key: k, code: k, bubbles: true}; document.dispatchEvent(new KeyboardEvent('keydown', o)); window.dispatchEvent(new KeyboardEvent('keydown', o)); };
    kd('ArrowRight'); kd('ArrowDown');
    setTimeout(() => { try { if (cv.toDataURL() === before) out.eff.push('Tras pulsar las flechas y esperar casi un segundo, el canvas no ha cambiado: la serpiente no se mueve o no se redibuja.'); } catch (e) {} finish(); }, 900);
  } else { finish(); }
}, 300));
</script>"""


def requirements(task):
    """Qué exige el enunciado, extraído con expresiones regulares (sin ejemplos de código)."""
    text = re.sub(r"```.*?```", " ", task, flags=re.S)
    need, seen = [], set()

    def add(sel, why):
        if sel not in seen:
            seen.add(sel)
            need.append({"sel": sel, "why": why})
    for i in re.findall(r'\bid="([\w-]+)"', text):
        add(f"#{i}", f'un elemento con id="{i}"')
    for c in re.findall(r'\bclass="([\w-]+)"', text) + re.findall(r'clase "([\w-]+)"', text):
        add(f".{c}", f'un elemento con la clase "{c}" (tras añadir elementos, marcarlos y usar los filtros)')
    for a, v in re.findall(r'\b(data-[\w-]+)="([\w-]+)"', text):
        add(f'[{a}="{v}"]', f'un elemento con {a}="{v}"')
    m = re.search(r"<title>[^:\n]*:\s*([^\n]+)", text)
    title = m.group(1).strip().strip("`.") if m else None
    swapped = {a.lower() for a in re.findall(r"pasa de (#[0-9a-fA-F]{6}) a ", text)}
    hexes = [h for h in dict.fromkeys(re.findall(r"#[0-9a-fA-F]{6}\b", text)) if h.lower() not in swapped]
    live = []
    for sent in re.split(r"(?<=[.;])\s", text):
        if re.search(r"actualizad[oa] en cada cambio|se actualiza en cada", sent, re.I):
            live += re.findall(r'\bid="([\w-]+)"', sent)
    kw = [k for k in ("line-through", "display: none", "accent-color") if re.search(re.escape(k), text, re.I)]
    globals_ = [g for g in dict.fromkeys(re.findall(r"`(juego(?:\.\w+)?)`", text))]
    rules = {
        "globals": globals_,
        "keys": bool(re.search(r"flechas|arrow", text, re.I)),
        "live": live,
        "enter": bool(re.search(r"pulsando enter|tecla enter|con enter", text, re.I)),
        "keywords": kw,
        "innerHTML": bool(re.search(r"no uses innerhtml", text, re.I)),
        "inline": bool(re.search(r"sin atributos inline|nada de onclick", text, re.I)),
        "external": bool(re.search(r"nada de https?|sin librer[ií]as", text, re.I)),
        "one_script": bool(re.search(r"un solo `?<script>", text, re.I)),
    }
    return need, title, hexes, rules


def check(code, task):
    need, title, hexes, rules = requirements(task)
    problems = []
    low = code.lower()
    if rules["innerHTML"] and "innerhtml" in low:
        problems.append("Usas innerHTML y el enunciado lo prohíbe: crea los nodos con document.createElement y textContent.")
    if rules["inline"] and re.search(r"\son\w+\s*=", low):
        problems.append("Hay atributos inline (onclick=...) y el enunciado los prohíbe: usa addEventListener.")
    if rules["external"] and re.search(r"https?://", low):
        problems.append("Hay recursos o URLs externas y el enunciado las prohíbe.")
    if rules["one_script"] and len(re.findall(r"<script\b", low)) != 1:
        problems.append(f"El enunciado pide un solo <script> y hay {len(re.findall(r'<script\b', low))}.")
    forms = {"display: none": r"display\s*[:=][^;\n]*none"}  # CSS o JS (style.display = 'none') valen igual
    for k in rules["keywords"]:
        if not re.search(forms.get(k, re.escape(k)), low):
            problems.append(f"El enunciado menciona `{k}` y no aparece en tu código.")
    for h in hexes:
        if h.lower() not in low:
            problems.append(f"El color {h} del enunciado no aparece en el código.")
    work = pathlib.Path(tempfile.mkdtemp(prefix="htmlchk_"))
    try:
        page = code
        smoke = SMOKE.replace("__CFG__", json.dumps({"need": need, "live": rules["live"], "enter": rules["enter"], "globals": rules["globals"], "keys": rules["keys"]}))
        if re.search(r"<head[^>]*>", page, re.I):
            page = re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + PROBE, page, count=1, flags=re.I)
        else:
            page = PROBE + page
        page = re.sub(r"</body>", lambda m: smoke + "</body>", page, count=1, flags=re.I) if re.search(r"</body>", page, re.I) else page + smoke
        f = work / "p.html"
        f.write_text(page, encoding="utf-8")
        prof = work / "prof"
        r = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={prof}", "--virtual-time-budget=7000",
                            "--allow-file-access-from-files", "--dump-dom", f.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=90, creationflags=NOWIN)
        m = re.search(r'<pre id="__chk"[^>]*>(.*?)</pre>', r.stdout, re.S)
        if not m:
            return False, "La página no terminó de cargar o su JavaScript se rompió antes de acabar (no se pudo comprobar nada)."
        res = json.loads(re.sub(r"&quot;", '"', re.sub(r"&amp;", "&", m.group(1))))
    except subprocess.TimeoutExpired:
        return False, "La página no terminó de cargar (¿bucle infinito?)."
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if title is not None and res["title"].strip() != title:
        problems.append(f'El <title> debe ser exactamente "{title}" y es "{res["title"]}".')
    for e in res["errs"][:4]:
        problems.append(f"Error de JavaScript: {e}")
    for e in res.get("eff", []):
        problems.append(e)
    for n in res["missing"]:
        problems.append(f'Falta {n["why"]}.')
    return (not problems), ("\n".join(f"- {p}" for p in problems) if problems else "ok")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    task = pathlib.Path(sys.argv[2]).read_text(encoding="utf-8")
    ok, rep = check(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"), task)
    print(ok, "\n" + rep)
