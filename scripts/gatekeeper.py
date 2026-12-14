"""Gatekeeper for the model: listens with nothing loaded, starts llama-server on the first request and stops it when idle.

Usage: python -I scripts/gatekeeper.py [--listen=8088] [--idle=600] [--moe] [--ctx=N]
Apps point to http://localhost:8088/v1. Every other argument is passed on to serve.py.
"""
import http.client
import http.server
import json
import pathlib
import socket
import subprocess
import sys
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
options = dict(a.lstrip("-").split("=", 1) for a in sys.argv[1:] if a.startswith(("--listen=", "--idle=")))
PORT = int(options.get("listen", 8088))
BACKEND = PORT + 2
IDLE = float(options.get("idle", 600))
EXTRA = [a for a in sys.argv[1:] if not a.startswith(("--listen=", "--idle="))]

# llama-server only listens on IPv4; connecting by name would try IPv6 first and wait for it to fail on every request
IPV4 = socket.getaddrinfo("localhost", None, socket.AF_INET)[0][4][0]

lock = threading.Lock()
state = {"proc": None, "active": 0, "last": time.time()}


def command_line():
    return [sys.executable.replace("pythonw.exe", "python.exe"), "-I", str(ROOT / "scripts" / "serve.py"), str(BACKEND), *EXTRA]


def healthy():
    try:
        c = http.client.HTTPConnection(IPV4, BACKEND, timeout=10)
        c.request("GET", "/health")
        return c.getresponse().status == 200
    except OSError:
        return False


def start():
    with lock:
        p = state["proc"]
        if p and p.poll() is None and healthy():
            return
        if not p or p.poll() is not None:
            (ROOT / "tools").mkdir(exist_ok=True)
            with open(ROOT / "tools" / "gatekeeper_llama.log", "w") as log:
                state["proc"] = subprocess.Popen(command_line(), stdout=log, stderr=subprocess.STDOUT, creationflags=NOWIN)
        for _ in range(600):
            if healthy():
                return
            if state["proc"].poll() is not None:
                raise RuntimeError("llama-server did not start; see tools/gatekeeper_llama.log")
            time.sleep(0.5)
        raise RuntimeError("llama-server took more than 5 minutes to start")


def stop():
    p, state["proc"] = state["proc"], None
    if p and p.poll() is None:
        if sys.platform == "win32":  # serve.py starts llama-server as a child: stop the whole tree
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, creationflags=NOWIN)
        else:
            p.terminate()
        p.wait()


def watch():
    while True:
        time.sleep(min(IDLE, 5))
        with lock:
            if state["proc"] and not state["active"] and time.time() - state["last"] > IDLE:
                stop()


class Gatekeeper(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body):
        payload = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", self.headers.get("Origin") or "*")
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", self.headers.get("Origin") or "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        # apps query this when they open: it must not load the model
        if self.path == "/health":
            return self.reply(200, {"status": "ok"})
        if self.path in ("/v1/models", "/models") and not (state["proc"] and healthy()):
            return self.reply(200, {"object": "list", "data": [{"id": "local", "object": "model", "owned_by": "local"}]})
        self.forward()

    def do_POST(self):
        self.forward()

    def forward(self):
        # a foreign website that resolves its domain to this PC arrives with a different Host
        if (self.headers.get("Host") or "").rsplit(":", 1)[0] not in ("localhost", "[::1]", IPV4):
            return self.reply(403, {"error": "local requests only"})
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        with lock:
            state["active"] += 1
        sent = False
        try:
            start()
            c = http.client.HTTPConnection(IPV4, BACKEND, timeout=900)
            headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "connection", "content-length")}
            c.request(self.command, self.path, body or None, headers)
            r = c.getresponse()
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in ("transfer-encoding", "connection", "server", "date"):
                    self.send_header(k, v)
            self.end_headers()  # no Content-Length: closing the connection marks the end (streaming replies)
            sent = True
            while chunk := r.read1(65536):
                self.wfile.write(chunk)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # the app closed the connection
        except (RuntimeError, OSError) as e:
            if not sent:
                self.reply(502, {"error": str(e)})
        finally:
            with lock:
                state["active"] -= 1
                state["last"] = time.time()


def serve():
    # listen on every address of "localhost" (IPv4 and IPv6) so that no app waits while trying the missing one
    servers = []
    for family, *_, address in socket.getaddrinfo("localhost", PORT, type=socket.SOCK_STREAM):
        cls = type("Escucha", (http.server.ThreadingHTTPServer,), {"address_family": family})
        servers.append(cls(address[:2], Gatekeeper))
    threading.Thread(target=watch, daemon=True).start()
    for other in servers[1:]:
        threading.Thread(target=other.serve_forever, daemon=True).start()
    try:
        servers[0].serve_forever()
    finally:
        stop()


if __name__ == "__main__":
    serve()
