"""Juego de la serpiente en HTML: el modelo pelado (primer intento) contra el agente con verificación.

Uso: python -I scripts/snake_eval.py <etiqueta> [--moe] [--steps 6]
Puntúa con pruebas de comportamiento que el agente no ve: conducen la partida llamando a juego.paso()
(sin depender de temporizadores) y leen píxeles del canvas. Guarda todo en data/html/<etiqueta>/.
"""
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")
import agent as ag  # noqa: E402
import html_compare as hc  # noqa: E402

ROOT, PORT = hc.ROOT, hc.PORT

SPEC1 = """Escribe el juego de la serpiente en UN único fichero HTML (HTML + CSS + JS dentro). Cumple EXACTAMENTE estos requisitos:

1. `<title>` exacto: Serpiente
2. Un `<canvas id="tablero">` de 400x400 píxeles (atributos width y height). Cuadrícula de 20x20 celdas de 20 px. Fondo del canvas #0f1318, serpiente #3ecf8e, comida #ff5d5d. Cada celda ocupada se pinta rellenando casi toda la celda (el centro de la celda debe tener ese color).
3. Un `<div id="puntos">` que muestra siempre "Puntos: N". Un `<div id="mensaje">` oculto (display: none) salvo cuando termina la partida, que muestra "Fin del juego". Un `<button id="reiniciar">` con el texto "Reiniciar".
4. Expón el estado en un objeto global `window.juego` con estas propiedades normales (el juego las lee y escribe en cada paso, no copias):
   - `serpiente`: array de objetos {x, y} en celdas (0 a 19), con la CABEZA en el índice 0.
   - `comida`: objeto {x, y}.
   - `direccion`: "derecha", "izquierda", "arriba" o "abajo".
   - `estado`: "espera", "jugando", "pausa" o "terminado".
   - `puntos`: número entero.
   - `paso()`: función que avanza la partida UN paso (un tick).
5. Estado inicial: serpiente de 3 celdas [{x:10,y:10},{x:9,y:10},{x:8,y:10}], dirección "derecha", estado "espera" (no se mueve hasta que el jugador pulsa una tecla de dirección o Espacio), puntos 0.
6. Controles: flechas y W A S D (mayúscula o minúscula) cambian `direccion`; en estado "espera" la primera dirección pulsada pasa el estado a "jugando". No se permite girar 180 grados (si va hacia arriba, ignorar "abajo"). Espacio alterna entre "jugando" y "pausa". La tecla R reinicia la partida (igual que el botón #reiniciar): estado inicial del punto 5.
7. `juego.paso()` solo avanza si el estado es "jugando": mueve la cabeza una celda en `direccion`. Si la nueva cabeza coincide con `juego.comida`: la serpiente crece una celda (la cola no se quita), `puntos` sube 10, y la comida pasa a una celda libre aleatoria (no ocupada por la serpiente). Si no, la cola avanza.
8. Si la cabeza sale del tablero o choca con el cuerpo, `estado` pasa a "terminado" y se muestra el mensaje "Fin del juego". Con el estado "terminado", `paso()` no hace nada.
9. Mientras el estado es "jugando", un `setInterval` de 150 ms llama a `paso()`. Dibuja el canvas tras cada cambio de estado.
10. Un solo `<script>`. Sin librerías ni recursos externos (nada de http:// ni https://). Sin atributos inline (nada de onclick=).

Devuelve SOLO el código completo en un bloque ```html, sin explicaciones."""

SPEC2 = """Modifica tu juego y devuélvelo COMPLETO en un único bloque ```html (sin explicaciones). Cambios:

A. `juego.intervalo` (propiedad numérica, milisegundos entre pasos) vale 150 al empezar y baja 10 cada 5 comidas de la partida (mínimo 60); el temporizador usa el valor actual.
B. La mejor puntuación se guarda en localStorage con la clave "serpiente-mejor" (solo el número, como texto) cuando termina la partida y supera a la guardada, y se muestra siempre en un `<div id="mejor">` como "Mejor: N" (0 si no hay).
C. La tecla P alterna entre "jugando" y "pausa", igual que Espacio.
D. Todo lo demás debe seguir cumpliendo los requisitos originales, sin cambiar ids, nombres de propiedades ni claves."""

TEST = r"""
<script id="__t">
window.addEventListener('load', () => setTimeout(() => {
  const R = [], ok = (n, f) => { try { R.push([n, !!f()]); } catch (e) { R.push([n, false]); } };
  const $ = s => document.querySelector(s);
  const vis = el => !!el && el.offsetParent !== null && getComputedStyle(el).display !== 'none';
  const txt = s => ($(s) ? $(s).textContent.trim() : null);
  const codes = {' ': 'Space', ArrowUp: 'ArrowUp', ArrowDown: 'ArrowDown', ArrowLeft: 'ArrowLeft', ArrowRight: 'ArrowRight'};
  const press = k => { const o = {key: k, code: codes[k] || (k.length === 1 ? 'Key' + k.toUpperCase() : k), bubbles: true}; document.dispatchEvent(new KeyboardEvent('keydown', o)); };
  const J = () => window.juego;
  const cells = () => J().serpiente.map(s => s.x + ',' + s.y).join(' ');
  const food = (x, y) => { J().comida = {x, y}; };
  const pix = (cx, cy) => { const d = $('#tablero').getContext('2d').getImageData(cx * 20 + 10, cy * 20 + 10, 1, 1).data; return [d[0], d[1], d[2]].join(','); };

  ok('titulo', () => document.title === 'Serpiente');
  ok('canvas 400x400', () => $('#tablero').tagName === 'CANVAS' && $('#tablero').width === 400 && $('#tablero').height === 400);
  ok('window.juego completo', () => J() && Array.isArray(J().serpiente) && J().comida && typeof J().paso === 'function' && 'direccion' in J() && 'estado' in J() && 'puntos' in J());
  ok('estado inicial', () => cells() === '10,10 9,10 8,10' && J().direccion === 'derecha' && J().estado === 'espera' && J().puntos === 0);
  ok('texto puntos', () => txt('#puntos') === 'Puntos: 0');
  ok('mensaje oculto al inicio', () => !!$('#mensaje') && !vis($('#mensaje')));
  ok('boton reiniciar', () => $('#reiniciar') && $('#reiniciar').textContent.trim() === 'Reiniciar');
  press('ArrowUp');
  ok('primera flecha: jugando y arriba', () => J().direccion === 'arriba' && J().estado === 'jugando');
  J().paso();
  ok('paso mueve la cabeza', () => cells() === '10,9 10,10 9,10');
  press('ArrowDown');
  ok('sin giro de 180 grados', () => J().direccion === 'arriba');
  press('a'); const izq = J().direccion; press('W'); const arr = J().direccion;
  ok('WASD (a=izquierda, W=arriba)', () => izq === 'izquierda' && arr === 'arriba');
  food(10, 8); J().paso();
  ok('comer: crece 1', () => J().serpiente.length === 4 && cells().startsWith('10,8 10,9'));
  ok('comer: +10 puntos y texto', () => J().puntos === 10 && txt('#puntos') === 'Puntos: 10');
  ok('comida nueva valida y libre', () => { const c = J().comida; return !(c.x === 10 && c.y === 8) && c.x >= 0 && c.x < 20 && c.y >= 0 && c.y < 20 && !J().serpiente.some(s => s.x === c.x && s.y === c.y); });
  food(0, 19);
  for (let i = 0; i < 30 && J().estado !== 'terminado'; i++) J().paso();
  ok('muro: terminado', () => J().estado === 'terminado');
  ok('mensaje Fin del juego visible', () => vis($('#mensaje')) && /Fin del juego/.test(txt('#mensaje')));
  const congelada = cells(); J().paso();
  ok('terminado: paso no hace nada', () => cells() === congelada);
  ok('(v2) mejor puntuacion guardada = 10', () => localStorage.getItem('serpiente-mejor') === '10' && txt('#mejor') === 'Mejor: 10');
  press('r');
  ok('R reinicia', () => cells() === '10,10 9,10 8,10' && J().estado === 'espera' && J().puntos === 0 && J().direccion === 'derecha' && txt('#puntos') === 'Puntos: 0' && !vis($('#mensaje')));
  press('ArrowRight');
  for (const x of [11, 12, 13, 14]) { food(x, 10); J().paso(); }
  ok('comer 4 seguidas', () => J().serpiente.length === 7 && J().puntos === 40);
  ok('(v2) intervalo tras 4 comidas = 150', () => J().intervalo === 150);
  press('ArrowDown'); J().paso(); press('ArrowLeft'); J().paso(); press('ArrowUp'); J().paso();
  ok('choque consigo misma', () => J().estado === 'terminado');
  ok('(v2) mejor puntuacion = 40', () => localStorage.getItem('serpiente-mejor') === '40' && txt('#mejor') === 'Mejor: 40');
  $('#reiniciar').click();
  ok('boton Reiniciar', () => cells() === '10,10 9,10 8,10' && J().estado === 'espera' && !vis($('#mensaje')));
  press('ArrowRight');
  for (let x = 11; x <= 15; x++) { food(x, 10); J().paso(); }
  ok('(v2) intervalo baja a 140 tras 5 comidas', () => J().intervalo === 140);
  press('r');
  ok('(v2) intervalo vuelve a 150 al reiniciar', () => J().intervalo === 150);
  press('ArrowRight'); press('p');
  ok('(v2) P pausa', () => J().estado === 'pausa');
  press('p');
  ok('(v2) P reanuda', () => J().estado === 'jugando');
  press(' ');
  ok('Espacio pausa', () => J().estado === 'pausa');
  press(' ');
  ok('Espacio reanuda', () => J().estado === 'jugando');
  const h0 = J().serpiente[0].x;
  setTimeout(() => {
    ok('se mueve solo (>=3 celdas en 0,8 s)', () => J().estado === 'jugando' && J().serpiente[0].x - h0 >= 3);
    ok('pixel cabeza #3ecf8e', () => pix(J().serpiente[0].x, J().serpiente[0].y) === '62,207,142');
    ok('pixel cola #3ecf8e', () => { const t = J().serpiente[J().serpiente.length - 1]; return pix(t.x, t.y) === '62,207,142'; });
    ok('pixel comida #ff5d5d', () => pix(J().comida.x, J().comida.y) === '255,93,93');
    ok('fondo #0f1318 (pixel o CSS del canvas)', () => { const free = [[0, 0], [19, 0], [0, 19], [19, 19], [0, 10]].find(([x, y]) => !J().serpiente.some(s => s.x === x && s.y === y) && !(J().comida.x === x && J().comida.y === y)); const d = $('#tablero').getContext('2d').getImageData(free[0] * 20 + 10, free[1] * 20 + 10, 1, 1).data; if (d[3] === 255) return d[0] === 15 && d[1] === 19 && d[2] === 24; let e = $('#tablero'); while (e) { const c = getComputedStyle(e).backgroundColor; if (c !== 'rgba(0, 0, 0, 0)' && c !== 'transparent') return c === 'rgb(15, 19, 24)'; e = e.parentElement; } return false; });
    const out = document.createElement('pre'); out.id = '__res'; out.style.display = 'none'; out.textContent = JSON.stringify(R); document.body.appendChild(out);
  }, 800);
}, 400));
</script>"""


def chrome_run(html_path, shot=None):
    import shutil
    def base_for(tag):
        prof = ROOT / "tools" / f"chrome_prof_snake_{tag}"
        shutil.rmtree(prof, ignore_errors=True)
        return [hc.CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={prof}", "--virtual-time-budget=9000", "--allow-file-access-from-files"]
    dom = subprocess.run(base_for("dom") + ["--dump-dom", html_path.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=120, creationflags=hc.NOWIN).stdout
    m = re.search(r'<pre id="__res"[^>]*>(.*?)</pre>', dom, re.S)
    res = json.loads(re.sub(r"&amp;", "&", re.sub(r"&quot;", '"', m.group(1)))) if m else None
    if shot:
        subprocess.run(base_for("shot") + ["--hide-scrollbars", "--window-size=460,560", f"--screenshot={shot}", html_path.as_uri()], capture_output=True, timeout=120, creationflags=hc.NOWIN)
    return res


def score(code, v, out, tag):
    f = out / f"{tag}_{v}_test.html"
    f.write_text(re.sub(r"</body>", lambda m: TEST + "</body>", code, count=1, flags=re.I) if re.search(r"</body>", code, re.I) else code + TEST, encoding="utf-8")
    res = chrome_run(f, shot=str(out / f"{tag}_{v}.png"))
    low = code.lower()
    st = [("un solo <script>", len(re.findall(r"<script\b", low)) == 1), ("sin on* inline", not re.search(r"\son\w+\s*=", low)), ("sin recursos externos", not re.search(r"https?://", low))]
    rows = [(n, ok) for n, ok in (res or []) if v == "v2" or "(v2)" not in n]
    return {"aciertos": sum(ok for _, ok in rows) + sum(ok for _, ok in st), "total": len(rows) + len(st), "corre": res is not None, "fallos": [n for n, ok in rows + st if not ok]}


def main():
    label, moe = sys.argv[1], "--moe" in sys.argv
    steps = int(sys.argv[sys.argv.index("--steps") + 1]) if "--steps" in sys.argv else 6
    out = ROOT / "data" / "html" / label
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=hc.NOWIN)
    time.sleep(2)
    log = open(ROOT / "tools" / f"snake_{label}.log", "w")
    srv = subprocess.Popen([sys.executable, "-I", str(ROOT / "scripts" / "serve.py"), str(PORT)] + (["--moe"] if moe else []), stdout=log, stderr=subprocess.STDOUT, creationflags=hc.NOWIN)
    info = {"label": label, "moe": moe}
    try:
        for _ in range(900):
            try:
                with urllib.request.urlopen(f"http://localhost:{PORT}/health", timeout=3) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(1)
        say = lambda tag: (lambda s: print(f"  [{label} {tag}] {s}", flush=True))
        t0 = time.time()
        r1 = ag.agent(SPEC1, "html", steps=steps, port=PORT, log=say("v1"))
        t1 = time.time() - t0
        task2 = (SPEC1 + "\n\nTu versión actual del juego:\n```html\n" + r1["code"] + "\n```\n\nAplica estos cambios a tu versión actual y devuelve el juego COMPLETO "
                 "(los requisitos originales siguen vigentes):\n" + SPEC2.split("Cambios:", 1)[1])
        t0 = time.time()
        r2 = ag.agent(task2, "html", steps=steps, port=PORT, log=say("v2"), spec=SPEC1 + "\n" + SPEC2)
        t2 = time.time() - t0
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(srv.pid)], capture_output=True, creationflags=hc.NOWIN)
        subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=hc.NOWIN)
    for v, r, secs in (("v1", r1, t1), ("v2", r2, t2)):
        (out / f"final_{v}.html").write_text(r["code"], encoding="utf-8")
        (out / f"primero_{v}.html").write_text(r["first"], encoding="utf-8")
        info[v] = {"primer_intento": score(r["first"], v, out, "primero"), "final": score(r["code"], v, out, "final"), "pasos": r["steps"], "traza": r["log"], "segundos": round(secs)}
        d = info[v]
        print(f"{label} {v}: 1er intento {d['primer_intento']['aciertos']}/{d['primer_intento']['total']} | final {d['final']['aciertos']}/{d['final']['total']} | pasos {d['pasos']} | {d['segundos']} s", flush=True)
        print(f"   fallan 1er intento: {d['primer_intento']['fallos']}", flush=True)
        print(f"   fallan final:       {d['final']['fallos']}", flush=True)
    (out / "resultado.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
