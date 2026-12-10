"""Compara dos modelos programando una página HTML con requisitos exactos, y la verifica en Chrome sin ventana.

Uso: python -I scripts/html_compare.py <etiqueta> [--moe]
Arranca su propio llama-server (7B con drafter, o --moe), pide la página, pide un cambio sobre ella y
ejecuta pruebas de comportamiento dentro de la página (DOM, eventos, localStorage). Guarda en data/html/<etiqueta>/.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(__file__).resolve().parent.parent
CHROME = os.environ.get("NGM_CHROME") or shutil.which("chrome") or shutil.which("google-chrome") or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PORT = 8089

SPEC1 = """Escribe UNA página web en un único fichero HTML (HTML + CSS + JS dentro del mismo fichero). Es una lista de tareas. Cumple EXACTAMENTE estos requisitos:

1. `<title>` exacto: Panel de Tareas
2. Fondo del `body` #0f1318 y texto #e8edf2. Color de acento #4da3ff (botones y casilla marcada).
3. Un `<input type="text">` con id="nueva" y un botón con id="anadir" y texto "Añadir".
4. Una lista `<ul id="lista">`. Cada tarea es un `<li>` con: una casilla `<input type="checkbox">`, un `<span class="texto">` con el texto y un botón `<button class="borrar">` con el texto "✕".
5. Añadir con el botón o pulsando Enter en el input. Si el texto está vacío o solo tiene espacios, NO se añade nada. Tras añadir, el input queda vacío.
6. Un `<span id="contador">` que muestra siempre "Pendientes: N" (N = tareas sin marcar), actualizado en cada cambio.
7. Al marcar una tarea, su `<li>` recibe la clase "hecha" y su texto se ve tachado (line-through).
8. Tres botones de filtro con atributo data-filtro="todas", data-filtro="pendientes" y data-filtro="hechas". El filtro activo lleva la clase "activo". Los `<li>` que no corresponden al filtro quedan ocultos (display: none).
9. El botón "✕" elimina esa tarea.
10. Las tareas se guardan en localStorage con la clave "tareas-v1" como JSON (array de objetos con las propiedades "texto" y "hecha") y se cargan al abrir la página.
11. Un solo `<script>` al final del body. Sin atributos inline (nada de onclick=). Sin librerías ni recursos externos (nada de http:// ni https://). No uses innerHTML.

Devuelve SOLO el código completo en un bloque ```html, sin explicaciones."""

SPEC2 = """Modifica la página anterior y devuélvela COMPLETA en un único bloque ```html (sin explicaciones). Cambios:

A. El color de acento pasa de #4da3ff a #3ecf8e en todas partes.
B. Añade un botón con id="limpiar" y texto "Limpiar hechas" que elimina todas las tareas marcadas (y actualiza contador y almacenamiento).
C. El texto del contador pasa a "Pendientes: N de T" (T = total de tareas).
D. Todo lo demás debe seguir cumpliendo los requisitos originales, sin cambiar ids, clases ni la clave de localStorage."""

TEST_JS = r"""
<script id="__t">
window.addEventListener('load', () => setTimeout(() => {
  const R = [], ok = (n, f) => { try { R.push([n, !!f()]); } catch (e) { R.push([n, false]); } };
  const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
  const vis = el => el.offsetParent !== null && getComputedStyle(el).display !== 'none';
  const ev = (el, t, k) => el.dispatchEvent(new KeyboardEvent(t, {key: k, code: k, keyCode: 13, which: 13, bubbles: true}));
  const add = t => { $('#nueva').value = t; $('#anadir').click(); };
  const cnt = () => $('#contador').textContent.trim();
  ok('titulo', () => document.title === 'Panel de Tareas');
  ok('fondo body', () => getComputedStyle(document.body).backgroundColor === 'rgb(15, 19, 24)');
  ok('color texto', () => getComputedStyle(document.body).color === 'rgb(232, 237, 242)');
  ok('input y boton', () => $('#nueva').type === 'text' && $('#anadir').textContent.trim() === 'Añadir');
  ok('contador inicial', () => /^Pendientes: 0/.test(cnt()));
  add('Comprar pan');
  ok('anadir con boton', () => $$('#lista li').length === 1);
  ok('estructura li', () => { const l = $('#lista li'); return l.querySelector('input[type=checkbox]') && l.querySelector('span.texto').textContent.trim() === 'Comprar pan' && l.querySelector('button.borrar').textContent.trim() === '✕'; });
  ok('input vacio tras anadir', () => $('#nueva').value === '');
  $('#nueva').value = 'Llamar a Ana'; ev($('#nueva'), 'keydown', 'Enter'); ev($('#nueva'), 'keypress', 'Enter'); ev($('#nueva'), 'keyup', 'Enter');
  ok('enter anade exactamente una', () => $$('#lista li').length === 2);
  add('   '); add('');
  ok('vacio no anade', () => $$('#lista li').length === 2);
  ok('contador 2', () => /^Pendientes: 2/.test(cnt()));
  const cb = $$('#lista li input[type=checkbox]')[0]; cb.click();
  ok('clase hecha', () => $$('#lista li')[0].classList.contains('hecha'));
  ok('tachado', () => { const li = $$('#lista li')[0]; return getComputedStyle(li).textDecorationLine.includes('line-through') || getComputedStyle(li.querySelector('.texto')).textDecorationLine.includes('line-through'); });
  ok('contador 1', () => /^Pendientes: 1/.test(cnt()));
  ok('filtros existen', () => ['todas', 'pendientes', 'hechas'].every(f => $('[data-filtro="' + f + '"]')));
  $('[data-filtro="hechas"]').click();
  const shown = () => $$('#lista li').filter(vis).map(l => (l.querySelector('.texto') || l).textContent.trim());
  ok('filtro hechas', () => JSON.stringify(shown()) === '["Comprar pan"]');
  ok('clase activo', () => $('[data-filtro="hechas"]').classList.contains('activo') && !$('[data-filtro="todas"]').classList.contains('activo'));
  $('[data-filtro="pendientes"]').click();
  ok('filtro pendientes', () => JSON.stringify(shown()) === '["Llamar a Ana"]');
  $('[data-filtro="todas"]').click();
  ok('filtro todas', () => shown().length === 2);
  ok('filtro oculta con display:none (literal)', () => { $('[data-filtro="hechas"]').click(); const r = $$('#lista li').length === 2; $('[data-filtro="todas"]').click(); return r; });
  ok('localStorage formato', () => { const j = JSON.parse(localStorage.getItem('tareas-v1')); return Array.isArray(j) && j.length === 2 && j[0].texto === 'Comprar pan' && j[0].hecha === true && j[1].hecha === false; });
  ok('acento 1', () => getComputedStyle($('#anadir')).backgroundColor === 'rgb(77, 163, 255)' || getComputedStyle($('#anadir')).borderColor === 'rgb(77, 163, 255)' || getComputedStyle($('#anadir')).color === 'rgb(77, 163, 255)');
  ok('acento 2 (v2)', () => getComputedStyle($('#anadir')).backgroundColor === 'rgb(62, 207, 142)' || getComputedStyle($('#anadir')).borderColor === 'rgb(62, 207, 142)' || getComputedStyle($('#anadir')).color === 'rgb(62, 207, 142)');
  ok('limpiar existe (v2)', () => $('#limpiar') && $('#limpiar').textContent.trim() === 'Limpiar hechas');
  ok('contador T (v2)', () => /^Pendientes: 1 de 2$/.test(cnt()));
  if ($('#limpiar')) { $('#limpiar').click(); }
  ok('limpiar borra hechas (v2)', () => shown().length === 1 && shown()[0] === 'Llamar a Ana');
  ok('borrar', () => { const n = $$('#lista li').length; $('#lista li button.borrar').click(); return $$('#lista li').length === n - 1; });
  ['Revisar correo', 'Estudiar GDScript', 'Hacer ejercicio'].forEach(add);
  $$('#lista li input[type=checkbox]')[1] && $$('#lista li input[type=checkbox]')[1].click();
  const out = document.createElement('pre'); out.id = '__res'; out.style.display = 'none'; out.textContent = JSON.stringify(R); document.body.appendChild(out);
}, 400));
</script>"""


def chat(messages, max_tokens=4000):
    body = {"messages": messages, "temperature": 0, "max_tokens": max_tokens}
    req = urllib.request.Request(f"http://localhost:{PORT}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        d = json.load(r)
    return d["choices"][0]["message"]["content"], d["usage"]["completion_tokens"], time.time() - t0


def extract(reply):
    m = re.search(r"```html\s*\n(.*?)```", reply, re.S) or re.search(r"```\w*\s*\n(.*?)```", reply, re.S)
    return (m.group(1) if m else reply).strip()


def static_checks(html, v2):
    low = html.lower()
    return [
        ("un solo <script>", len(re.findall(r"<script\b", low)) == 1),
        ("sin atributos inline on*", not re.search(r"\son\w+\s*=", low)),
        ("sin recursos externos", not re.search(r"https?://", low)),
        ("sin innerHTML", "innerhtml" not in low),
        ("fichero único (sin <link>)", "<link" not in low),
    ]


def chrome(html_path, shot=None):
    """Carga la página con las pruebas inyectadas; devuelve (resultados, ruta de captura)."""
    def base_for(tag):  # perfil nuevo en cada carga: el localStorage de una ejecución no debe llegar a la siguiente
        prof = ROOT / "tools" / f"chrome_prof_{tag}"
        shutil.rmtree(prof, ignore_errors=True)
        return [CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={prof}", "--virtual-time-budget=6000", "--allow-file-access-from-files"]
    url = html_path.as_uri()
    dom = subprocess.run(base_for("dom") + ["--dump-dom", url], capture_output=True, text=True, encoding="utf-8", timeout=120, creationflags=NOWIN).stdout
    m = re.search(r'<pre id="__res"[^>]*>(.*?)</pre>', dom, re.S)
    res = json.loads(re.sub(r"&quot;", '"', m.group(1))) if m else None
    if shot:
        subprocess.run(base_for("shot") + ["--hide-scrollbars", "--window-size=760,640", f"--screenshot={shot}", url], capture_output=True, timeout=120, creationflags=NOWIN)
    return res


def retest(label):
    out = ROOT / "data" / "html" / label
    info = json.loads((out / "resultado.json").read_text(encoding="utf-8"))
    for v in ("v1", "v2"):
        h = (out / f"{v}.html").read_text(encoding="utf-8")
        test = out / f"{v}_test.html"
        test.write_text(re.sub(r"</body>", lambda m: TEST_JS + "</body>", h, count=1, flags=re.I) if re.search(r"</body>", h, re.I) else h + TEST_JS, encoding="utf-8")
        res = chrome(test, shot=str(out / f"{v}.png"))
        st = static_checks(h, v == "v2")
        literal = [ok for n, ok in (res or []) if "(literal)" in n]
        rows = [(n, ok) for n, ok in (res or []) if "(literal)" not in n and (v == "v2" or "(v2)" not in n)]
        if v == "v2":
            rows = [(n, ok) for n, ok in rows if n != "acento 1"]
        info[v] = {"pruebas_dom": rows, "estaticas": st, "corre": res is not None, "filtro_display_none": literal[0] if literal else None,
                   "aciertos": sum(ok for _, ok in rows) + sum(ok for _, ok in st), "total": len(rows) + len(st)}
    (out / "resultado.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    for v in ("v1", "v2"):
        d = info[v]
        print(f"{label} {v}: {d['aciertos']}/{d['total']}  (filtro con display:none: {d['filtro_display_none']})")
        for n, ok in d["pruebas_dom"] + d["estaticas"]:
            if not ok:
                print(f"   FALLA: {n}")


def main():
    if sys.argv[1] == "--retest":
        return retest(sys.argv[2])
    label = sys.argv[1]
    moe = "--moe" in sys.argv
    out = ROOT / "data" / "html" / label
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=NOWIN)
    time.sleep(2)
    log = open(ROOT / "tools" / f"html_{label}.log", "w")
    srv = subprocess.Popen([sys.executable, "-I", str(ROOT / "scripts" / "serve.py"), str(PORT)] + (["--moe"] if moe else []), stdout=log, stderr=subprocess.STDOUT, creationflags=NOWIN)
    try:
        for _ in range(900):
            try:
                with urllib.request.urlopen(f"http://localhost:{PORT}/health", timeout=3) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(1)
        info = {"label": label, "moe": moe}
        msgs = [{"role": "user", "content": SPEC1}]
        r1, tok1, s1 = chat(msgs)
        h1 = extract(r1)
        msgs += [{"role": "assistant", "content": r1}, {"role": "user", "content": SPEC2}]
        r2, tok2, s2 = chat(msgs)
        h2 = extract(r2)
        info.update(tokens=[tok1, tok2], seconds=[round(s1, 1), round(s2, 1)], tok_s=[round(tok1 / s1, 1), round(tok2 / s2, 1)])
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(srv.pid)], capture_output=True, creationflags=NOWIN)
        subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=NOWIN)
    for v, h in (("v1", h1), ("v2", h2)):
        (out / f"{v}.html").write_text(h, encoding="utf-8")
        test = out / f"{v}_test.html"
        test.write_text(re.sub(r"</body>", lambda m: TEST_JS + "</body>", h, count=1, flags=re.I) if re.search(r"</body>", h, re.I) else h + TEST_JS, encoding="utf-8")
        res = chrome(test, shot=str(out / f"{v}.png"))
        st = static_checks(h, v == "v2")
        literal = [ok for n, ok in (res or []) if "(literal)" in n]
        # v1: no se exigen las pruebas marcadas (v2); v2: se exigen todas
        rows = [(n, ok) for n, ok in (res or []) if "(literal)" not in n and (v == "v2" or "(v2)" not in n)]
        if v == "v2":
            rows = [(n, ok) for n, ok in rows if n != "acento 1"]
        info[v] = {"pruebas_dom": rows, "estaticas": st, "corre": res is not None, "filtro_display_none": literal[0] if literal else None,
                   "aciertos": sum(ok for _, ok in rows) + sum(ok for _, ok in st), "total": len(rows) + len(st)}
    (out / "resultado.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    for v in ("v1", "v2"):
        d = info[v]
        print(f"{label} {v}: {d['aciertos']}/{d['total']}  (corre: {d['corre']})")
        for n, ok in d["pruebas_dom"] + d["estaticas"]:
            if not ok:
                print(f"   FALLA: {n}")
    print(f"{label}: tokens {info['tokens']}, seg {info['seconds']}, tok/s {info['tok_s']}")


if __name__ == "__main__":
    main()
