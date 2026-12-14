"""MCP server (stdio, standard library only) over data/docs.sqlite.

Tools: search_docs(query, k) and read_doc(id). Protocol: line-delimited JSON-RPC.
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
        "description": "Search the indexed documentation (Python stdlib and added sources). "
        "Use exact identifiers (e.g. 'os.path.join', 'Node2D look_at'). Filter with lang: python, javascript, csharp, rust, gdscript, godot (all of Godot). Returns id, title and excerpt.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "k": {"type": "integer", "default": 5}, "lang": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "read_doc",
        "description": "Read the full documentation fragment with that id (as returned by search_docs).",
        "inputSchema": {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]},
    },
]


def fts_terms(q):
    return re.findall(r"[A-Za-z_][A-Za-z0-9_]*", q)[:12]


GROUPS = {"gdscript": ["gdscript", "godot"], "csharp": ["csharp", "godot-cs", "godot"], "godot": ["gdscript", "godot", "godot-cs"]}


def search(query, k=5, lang=None):
    terms = fts_terms(query)
    if not terms:
        return "Empty query."
    k = max(1, min(int(k), 10))
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    langs = GROUPS.get(lang, [lang]) if lang else []
    flt = f"AND d.lang IN ({','.join('?' * len(langs))}) " if langs else ""
    sql = (
        "SELECT d.id, d.title, d.source, snippet(docs_fts, 1, '[', ']', ' … ', 28) "
        f"FROM docs_fts JOIN docs d ON d.id = docs_fts.rowid WHERE docs_fts MATCH ? {flt}"
        "ORDER BY bm25(docs_fts, 20.0, 1.0) LIMIT ?"
    )
    # all terms first (AND): an exact identifier beats a passing mention; then OR
    rows = con.execute(sql, (" AND ".join(f'"{t}"' for t in terms), *langs, k)).fetchall()
    if len(rows) < k:
        seen = {r[0] for r in rows}
        more = con.execute(sql, (" OR ".join(f'"{t}"' for t in terms), *langs, k + len(seen))).fetchall()
        rows += [r for r in more if r[0] not in seen][: k - len(rows)]
    if not rows:
        return "No results."
    return "\n\n".join(f"[{i}] {t}  ({s})\n{sn}" for i, t, s, sn in rows)


def read(doc_id):
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    r = con.execute("SELECT title, source, body FROM docs WHERE id=?", (int(doc_id),)).fetchone()
    return f"{r[0]} ({r[1]})\n\n{r[2]}" if r else "id not found."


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
        return None if mid is None else {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not supported"}}
    return None if mid is None else {"jsonrpc": "2.0", "id": mid, "result": res}


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")  # the client speaks UTF-8; the Windows default is cp1252
    for line in sys.stdin:
        if line.strip():
            out = handle(json.loads(line))
            if out:
                sys.stdout.write(json.dumps(out) + "\n")
                sys.stdout.flush()
