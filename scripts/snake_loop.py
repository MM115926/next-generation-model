"""Bucle de la skill verificador-local sobre la serpiente: puntuar -> devolver solo los fallos -> corregir (máx. 3 rondas).

Uso: python -I scripts/snake_loop.py <etiqueta> <dir_origen> [--moe] [--v 1|2]
Parte del código final guardado por snake_eval.py en data/html/<dir_origen>/final_v<N>.html.
"""
import json
import pathlib
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")
import agent as ag  # noqa: E402
import html_compare as hc  # noqa: E402
import snake_eval as se  # noqa: E402

HINTS = {
    "titulo": "El <title> debe ser exactamente «Serpiente».",
    "canvas 400x400": "Debe haber un <canvas id=\"tablero\"> con atributos width=400 y height=400.",
    "window.juego completo": "window.juego debe existir con las propiedades serpiente (array), comida, direccion, estado, puntos y la función paso(). Deben ser propiedades normales que el juego lee y escribe (no copias).",
    "estado inicial": "Al cargar: serpiente [{x:10,y:10},{x:9,y:10},{x:8,y:10}], direccion «derecha», estado «espera», puntos 0.",
    "texto puntos": "#puntos debe mostrar exactamente «Puntos: 0» al inicio.",
    "mensaje oculto al inicio": "#mensaje debe existir y estar oculto (display: none) mientras no termine la partida.",
    "boton reiniciar": "Debe existir <button id=\"reiniciar\"> con el texto «Reiniciar».",
    "primera flecha: jugando y arriba": "En estado «espera», pulsar ArrowUp debe poner direccion «arriba» Y estado «jugando».",
    "paso mueve la cabeza": "Con estado «jugando», juego.paso() debe mover la cabeza una celda en la dirección actual.",
    "sin giro de 180 grados": "Yendo hacia arriba, pulsar ArrowDown debe ignorarse (direccion sigue «arriba»); vale igual para las demás parejas opuestas.",
    "WASD (a=izquierda, W=arriba)": "Las teclas a y W (minúscula o mayúscula) deben cambiar la dirección a izquierda y arriba respectivamente.",
    "comer: crece 1": "Si juego.comida coincide con la nueva cabeza, la serpiente crece 1 celda (la cola no se quita).",
    "comer: +10 puntos y texto": "Al comer, juego.puntos sube 10 y #puntos muestra «Puntos: 10».",
    "comida nueva valida y libre": "Tras comer, juego.comida pasa a otra celda libre dentro del tablero (0-19) no ocupada por la serpiente.",
    "muro: terminado": "Si la cabeza sale del tablero, estado pasa a «terminado».",
    "mensaje Fin del juego visible": "Al terminar, #mensaje se hace visible con el texto «Fin del juego».",
    "terminado: paso no hace nada": "Con estado «terminado», juego.paso() no debe mover la serpiente.",
    "R reinicia": "La tecla R (r o R) debe reiniciar la partida en CUALQUIER estado, también cuando estado es «terminado» (que es cuando más se usa). Vuelve al estado inicial: serpiente de 3 celdas, direccion «derecha», estado «espera», puntos 0, #puntos «Puntos: 0» y #mensaje oculto.",
    "comer 4 seguidas": "Tras reiniciar y pulsar ArrowRight, comer 4 veces seguidas deja 7 celdas y 40 puntos.",
    "choque consigo misma": "Si la cabeza entra en una celda ocupada por el propio cuerpo, estado pasa a «terminado».",
    "boton Reiniciar": "Al hacer clic en #reiniciar se reinicia la partida (estado inicial) y #mensaje se oculta.",
    "Espacio pausa": "En estado «jugando», pulsar Espacio (key \" \") pone estado «pausa».",
    "Espacio reanuda": "En estado «pausa», pulsar Espacio vuelve a «jugando».",
    "se mueve solo (>=3 celdas en 0,8 s)": "Con estado «jugando», un setInterval de 150 ms debe llamar a paso(): en 0,8 s la cabeza avanza al menos 3 celdas.",
    "pixel cabeza #3ecf8e": "El centro de la celda de la cabeza en el canvas debe ser #3ecf8e (rellenar casi toda la celda).",
    "pixel cola #3ecf8e": "El centro de la celda de la cola debe ser #3ecf8e.",
    "pixel comida #ff5d5d": "El centro de la celda de la comida debe ser #ff5d5d.",
    "fondo #0f1318 (pixel o CSS del canvas)": "El fondo del canvas debe ser #0f1318.",
    "(v2) mejor puntuacion guardada = 10": "Al terminar una partida con 10 puntos, localStorage[\"serpiente-mejor\"] debe valer \"10\" (texto) y #mejor mostrar «Mejor: 10».",
    "(v2) mejor puntuacion = 40": "Al terminar otra partida con 40 puntos (mayor), localStorage[\"serpiente-mejor\"] pasa a \"40\" y #mejor muestra «Mejor: 40».",
    "(v2) intervalo tras 4 comidas = 150": "juego.intervalo vale 150 al empezar y sigue en 150 tras 4 comidas.",
    "(v2) intervalo baja a 140 tras 5 comidas": "juego.intervalo baja 10 cada 5 comidas de la partida (150 → 140 a la 5.ª) y el temporizador usa el valor actual.",
    "(v2) intervalo vuelve a 150 al reiniciar": "Al reiniciar, juego.intervalo vuelve a 150.",
    "(v2) P pausa": "La tecla P pasa de «jugando» a «pausa».",
    "(v2) P reanuda": "La tecla P pasa de «pausa» a «jugando».",
    "un solo <script>": "Debe haber un único <script>.",
    "sin on* inline": "Sin atributos inline (onclick=...).",
    "sin recursos externos": "Sin http:// ni https://.",
}


def feedback(fallos):
    lines = [f"- {HINTS.get(n, n)}" for n in fallos]
    return "\n".join(lines)


def main():
    label, src = sys.argv[1], sys.argv[2]
    moe = "--moe" in sys.argv
    v = "v" + (sys.argv[sys.argv.index("--v") + 1] if "--v" in sys.argv else "1")
    out = hc.ROOT / "data" / "html" / label
    out.mkdir(parents=True, exist_ok=True)
    spec = se.SPEC1 if v == "v1" else se.SPEC1 + "\n" + se.SPEC2
    code = (hc.ROOT / "data" / "html" / src / f"final_{v}.html").read_text(encoding="utf-8")
    subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=hc.NOWIN)
    time.sleep(2)
    log = open(hc.ROOT / "tools" / f"snakeloop_{label}.log", "w")
    srv = subprocess.Popen([sys.executable, "-I", str(hc.ROOT / "scripts" / "serve.py"), str(hc.PORT)] + (["--moe"] if moe else []), stdout=log, stderr=subprocess.STDOUT, creationflags=hc.NOWIN)
    hist = []
    try:
        for _ in range(900):
            try:
                with urllib.request.urlopen(f"http://localhost:{hc.PORT}/health", timeout=3) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(1)
        for ronda in range(0, 4):
            (out / f"ronda{ronda}_{v}.html").write_text(code, encoding="utf-8")
            r = se.score(code, v, out, f"ronda{ronda}")
            hist.append({"ronda": ronda, "aciertos": r["aciertos"], "total": r["total"], "fallos": r["fallos"]})
            print(f"{label} {v} ronda {ronda}: {r['aciertos']}/{r['total']}  fallan: {r['fallos']}", flush=True)
            if not r["fallos"] or ronda == 3:
                break
            task = (se.SPEC1 + ("\n\n" + se.SPEC2 if v == "v2" else "") + "\n\nTu versión actual del juego:\n```html\n" + code + "\n```\n\nHe ejecutado pruebas de comportamiento sobre ella y estas FALLAN:\n"
                    + feedback(r["fallos"]) + "\n\nCorrige solo esos fallos sin romper lo que ya funciona y devuelve el juego COMPLETO en un único bloque ```html.")
            res = ag.agent(task, "html", steps=3, port=hc.PORT, log=lambda s: print(f"    [{label}] {s}", flush=True), spec=spec)
            code = res["code"]
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(srv.pid)], capture_output=True, creationflags=hc.NOWIN)
        subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=hc.NOWIN)
    (out / f"historial_{v}.json").write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
