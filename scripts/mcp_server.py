"""Servidor MCP (stdio, solo stdlib) para que un cliente MCP delegue tareas secundarias al modelo local.

Herramientas: delegate_code, ask_local, search_docs, read_doc, local_model_status, stop_local_model.
Arranca el llama-server (7B Q4 + drafter) bajo demanda y lo apaga tras IDLE_S sin uso, para no
ocupar VRAM mientras se juega o se trabaja en Godot. Nada se escribe en stdout salvo JSON-RPC.
"""
import atexit
import json
import pathlib
import subprocess
import sys
import threading
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import agent  # noqa: E402
import docs_mcp  # noqa: E402
import langs  # noqa: E402

PORT = 8089
IDLE_S = 600
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LOG = HERE.parent / "tools" / "mcp_server.log"
state = {"proc": None, "last": time.time()}
lock = threading.Lock()


def log(msg):
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")


def healthy():
    try:
        with urllib.request.urlopen(f"http://localhost:{PORT}/health", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def ensure_server():
    with lock:
        state["last"] = time.time()
        if healthy():
            return
        log("arrancando llama-server")
        out = open(HERE.parent / "tools" / "mcp_llama.log", "w")
        state["proc"] = subprocess.Popen([sys.executable, "-I", str(HERE / "serve.py"), str(PORT)], stdout=out, stderr=subprocess.STDOUT, creationflags=NOWIN)
        for _ in range(240):
            if healthy():
                return
            if state["proc"].poll() is not None:
                raise RuntimeError("llama-server no arrancó; revisa tools/mcp_llama.log")
            time.sleep(1)
        raise TimeoutError("llama-server tardó más de 4 min en arrancar")


def stop_server():
    with lock:
        subprocess.call(["taskkill", "/F", "/IM", "llama-server.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NOWIN)  # sin capture_output: no crea hilos, vale en atexit
        state["proc"] = None
        log("llama-server parado")


def idle_watch():
    while True:
        time.sleep(30)
        if state["proc"] is not None and time.time() - state["last"] > IDLE_S and healthy():
            stop_server()


atexit.register(lambda: state["proc"] is not None and stop_server())

LANG_ENUM = {"type": "string", "enum": list(langs.LANGS)}
TOOLS = [
    {
        "name": "delegate_code",
        "description": "Delega a un modelo de código LOCAL (7B, gratis, sin red) una tarea de programación pequeña y autocontenida: "
        "una función, un script, utilidades, tests de una función pura, un cálculo con la API de Godot. El modelo consulta la documentación "
        "oficial del lenguaje, escribe el código con autotests, lo EJECUTA y lo corrige hasta que pase. Devuelve el código y si quedó VERIFICADO. "
        "Úsalo para trabajo secundario y barato; NO para arquitectura, código que toca varios ficheros ni decisiones de diseño. "
        "Revisa siempre el resultado antes de usarlo. Lenguajes: python, javascript, rust, csharp (con GodotSharp), gdscript (Godot 4.7).",
        "inputSchema": {"type": "object", "properties": {
            "task": {"type": "string", "description": "Enunciado completo y autocontenido, con firma y casos de ejemplo si se conocen."},
            "language": LANG_ENUM, "max_steps": {"type": "integer", "default": 5}}, "required": ["task", "language"]},
    },
    {
        "name": "ask_local",
        "description": "Pregunta rápida al modelo local de código (sin ejecutar nada): resumir un fragmento, explicar un error, generar boilerplate, "
        "una regex, un mensaje de commit. Respuesta sin verificar; puede equivocarse con APIs poco comunes.",
        "inputSchema": {"type": "object", "properties": {"prompt": {"type": "string"}, "max_tokens": {"type": "integer", "default": 600}}, "required": ["prompt"]},
    },
    docs_mcp.TOOLS[0],
    docs_mcp.TOOLS[1],
    {"name": "local_model_status", "description": "Dice si el modelo local está cargado en VRAM.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "stop_local_model", "description": "Descarga el modelo local de la VRAM (p. ej. antes de abrir un juego pesado).", "inputSchema": {"type": "object", "properties": {}}},
]


def call_tool(name, a):
    if name == "search_docs":
        return docs_mcp.search(a["query"], a.get("k", 5), a.get("lang"))
    if name == "read_doc":
        return docs_mcp.read(a["id"])
    if name == "local_model_status":
        return "cargado en VRAM" if healthy() else "no cargado (se arranca solo al usarlo, ~10 s)"
    if name == "stop_local_model":
        stop_server()
        return "modelo descargado"
    ensure_server()
    state["last"] = time.time()
    if name == "ask_local":
        body = {"messages": [{"role": "user", "content": a["prompt"]}], "temperature": 0, "max_tokens": min(int(a.get("max_tokens", 600)), 2000)}
        req = urllib.request.Request(f"http://localhost:{PORT}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.load(r)["choices"][0]["message"]["content"]
    if name == "delegate_code":
        r = agent.agent(a["task"], a["language"], min(int(a.get("max_steps", 5)), 8), PORT, log=log)
        head = "VERIFICADO: el código se ejecutó sin error con sus autotests." if r["verified"] else "SIN VERIFICAR: ningún intento pasó; trátalo como borrador."
        return f"{head} ({r['steps']} pasos)\n\n```{langs.FENCE[a['language']]}\n{r['code']}\n```"
    raise ValueError(f"herramienta desconocida: {name}")


def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        res = {"protocolVersion": msg["params"].get("protocolVersion", "2024-11-05"), "capabilities": {"tools": {}},
               "serverInfo": {"name": "local-coder", "version": "0.1"}}
    elif method == "tools/list":
        res = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            text = call_tool(msg["params"]["name"], msg["params"].get("arguments", {}))
            res = {"content": [{"type": "text", "text": text}]}
        except Exception as e:
            log(f"error en {msg['params'].get('name')}: {e!r}")
            res = {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}
    elif method == "ping":
        res = {}
    else:
        return None if mid is None else {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "método no soportado"}}
    return None if mid is None else {"jsonrpc": "2.0", "id": mid, "result": res}


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")  # el cliente habla UTF-8; el defecto de Windows es cp1252
    threading.Thread(target=idle_watch, daemon=True).start()
    for line in sys.stdin:
        if line.strip():
            out = handle(json.loads(line))
            if out:
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
