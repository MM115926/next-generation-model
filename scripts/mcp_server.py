"""MCP server (stdio, stdlib only) so that an MCP client can delegate side tasks to the local model.

Tools: delegate_code, ask_local, search_docs, read_doc, local_model_status, stop_local_model.
Starts llama-server (7B Q4 + drafter) on demand and stops it after IDLE_S without use, so as not to
hold VRAM while gaming or working in Godot. Nothing is written to stdout except JSON-RPC.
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
        log("starting llama-server")
        out = open(HERE.parent / "tools" / "mcp_llama.log", "w")
        state["proc"] = subprocess.Popen([sys.executable, "-I", str(HERE / "serve.py"), str(PORT)], stdout=out, stderr=subprocess.STDOUT, creationflags=NOWIN)
        for _ in range(240):
            if healthy():
                return
            if state["proc"].poll() is not None:
                raise RuntimeError("llama-server did not start; check tools/mcp_llama.log")
            time.sleep(1)
        raise TimeoutError("llama-server took more than 4 min to start")


def stop_server():
    with lock:
        subprocess.call(["taskkill", "/F", "/IM", "llama-server.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NOWIN)  # without capture_output: creates no threads, works inside atexit
        state["proc"] = None
        log("llama-server stopped")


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
        "description": "Delegates to a LOCAL code model (7B, free, no network) a small, self-contained programming task: "
        "a function, a script, utilities, tests for a pure function, a calculation with the Godot API. The model consults the official "
        "documentation of the language, writes the code with self-tests, RUNS it and fixes it until it passes. Returns the code and whether it ended up VERIFIED. "
        "Use it for cheap side work; NOT for architecture, code touching several files or design decisions. "
        "Always review the result before using it. Languages: python, javascript, rust, csharp (with GodotSharp), gdscript (Godot 4.7).",
        "inputSchema": {"type": "object", "properties": {
            "task": {"type": "string", "description": "Complete, self-contained task statement, with signature and example cases if known."},
            "language": LANG_ENUM, "max_steps": {"type": "integer", "default": 5}}, "required": ["task", "language"]},
    },
    {
        "name": "ask_local",
        "description": "Quick question to the local code model (nothing is run): summarize a snippet, explain an error, generate boilerplate, "
        "a regex, a commit message. Unverified answer; it may be wrong about uncommon APIs.",
        "inputSchema": {"type": "object", "properties": {"prompt": {"type": "string"}, "max_tokens": {"type": "integer", "default": 600}}, "required": ["prompt"]},
    },
    docs_mcp.TOOLS[0],
    docs_mcp.TOOLS[1],
    {"name": "local_model_status", "description": "Tells whether the local model is loaded in VRAM.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "stop_local_model", "description": "Unloads the local model from VRAM (e.g. before opening a heavy game).", "inputSchema": {"type": "object", "properties": {}}},
]


def call_tool(name, a):
    if name == "search_docs":
        return docs_mcp.search(a["query"], a.get("k", 5), a.get("lang"))
    if name == "read_doc":
        return docs_mcp.read(a["id"])
    if name == "local_model_status":
        return "loaded in VRAM" if healthy() else "not loaded (starts by itself when used, ~10 s)"
    if name == "stop_local_model":
        stop_server()
        return "model unloaded"
    ensure_server()
    state["last"] = time.time()
    if name == "ask_local":
        body = {"messages": [{"role": "user", "content": a["prompt"]}], "temperature": 0, "max_tokens": min(int(a.get("max_tokens", 600)), 2000)}
        req = urllib.request.Request(f"http://localhost:{PORT}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.load(r)["choices"][0]["message"]["content"]
    if name == "delegate_code":
        r = agent.agent(a["task"], a["language"], min(int(a.get("max_steps", 5)), 8), PORT, log=log)
        head = "VERIFIED: the code ran without error with its self-tests." if r["verified"] else "UNVERIFIED: no attempt passed; treat it as a draft."
        return f"{head} ({r['steps']} steps)\n\n```{langs.FENCE[a['language']]}\n{r['code']}\n```"
    raise ValueError(f"unknown tool: {name}")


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
            log(f"error in {msg['params'].get('name')}: {e!r}")
            res = {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}
    elif method == "ping":
        res = {}
    else:
        return None if mid is None else {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not supported"}}
    return None if mid is None else {"jsonrpc": "2.0", "id": mid, "result": res}


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")  # the client speaks UTF-8; the Windows default is cp1252
    threading.Thread(target=idle_watch, daemon=True).start()
    for line in sys.stdin:
        if line.strip():
            out = handle(json.loads(line))
            if out:
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
