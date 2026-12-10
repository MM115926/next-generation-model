"""Servidor MCP (stdio, solo librería estándar) sobre data/docs.sqlite.

Herramientas: search_docs(query, k) y read_doc(id). Protocolo: JSON-RPC por líneas.
"""
import json
import pathlib
import re
import sqlite3
import sys

DB = pathlib.Path(__file__).resolve().parent.parent / "data" / "docs.sqlite"

TOOLS = [
    {
        "name": "search_docs",
        "description": "Busca en la documentación indexada (stdlib de Python y fuentes añadidas). "
        "Usa identificadores exactos (p. ej. 'os.path.join', 'Node2D look_at'). Filtra con lang: python, javascript, csharp, rust, gdscript, godot (todo Godot). Devuelve id, título y extracto.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "k": {"type": "integer", "default": 5}, "lang": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "read_doc",
        "description": "Lee el fragmento completo de documentación con ese id (devuelto por search_docs).",
        "inputSchema": {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]},
    },
]


def fts_terms(q):
    return re.findall(r"[A-Za-z_][A-Za-z0-9_]*", q)[:12]


GROUPS = {"gdscript": ["gdscript", "godot"], "csharp": ["csharp", "godot-cs", "godot"], "godot": ["gdscript", "godot", "godot-cs"]}


def search(query, k=5, lang=None):
    terms = fts_terms(query)
    if not terms:
        return "Consulta vacía."
    k = max(1, min(int(k), 10))
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    langs = GROUPS.get(lang, [lang]) if lang else []
    flt = f"AND d.lang IN ({','.join('?' * len(langs))}) " if langs else ""
    sql = (
        "SELECT d.id, d.title, d.source, snippet(docs_fts, 1, '[', ']', ' … ', 28) "
        f"FROM docs_fts JOIN docs d ON d.id = docs_fts.rowid WHERE docs_fts MATCH ? {flt}"
        "ORDER BY bm25(docs_fts, 20.0, 1.0) LIMIT ?"
    )
    # primero todos los términos (AND): un identificador exacto gana a una mención suelta; luego OR
    rows = con.execute(sql, (" AND ".join(f'"{t}"' for t in terms), *langs, k)).fetchall()
    if len(rows) < k:
        seen = {r[0] for r in rows}
        more = con.execute(sql, (" OR ".join(f'"{t}"' for t in terms), *langs, k + len(seen))).fetchall()
        rows += [r for r in more if r[0] not in seen][: k - len(rows)]
    if not rows:
        return "Sin resultados."
    return "\n\n".join(f"[{i}] {t}  ({s})\n{sn}" for i, t, s, sn in rows)


def read(doc_id):
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    r = con.execute("SELECT title, source, body FROM docs WHERE id=?", (int(doc_id),)).fetchone()
    return f"{r[0]} ({r[1]})\n\n{r[2]}" if r else "id no encontrado."


def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        res = {"protocolVersion": msg["params"].get("protocolVersion", "2024-11-05"),
               "capabilities": {"tools": {}}, "serverInfo": {"name": "docs", "version": "0.1"}}
    elif method == "tools/list":
        res = {"tools": TOOLS}
    elif method == "tools/call":
        name, args = msg["params"]["name"], msg["params"].get("arguments", {})
        try:
            text = search(args["query"], args.get("k", 5), args.get("lang")) if name == "search_docs" else read(args["id"])
            res = {"content": [{"type": "text", "text": text}]}
        except Exception as e:
            res = {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}
    elif method == "ping":
        res = {}
    else:
        return None if mid is None else {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "método no soportado"}}
    return None if mid is None else {"jsonrpc": "2.0", "id": mid, "result": res}


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")  # el cliente habla UTF-8; el defecto de Windows es cp1252
    for line in sys.stdin:
        if line.strip():
            out = handle(json.loads(line))
            if out:
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
