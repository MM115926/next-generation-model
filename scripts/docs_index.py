"""Construye el índice de documentación (SQLite FTS5, BM25) que consulta el servidor MCP.

Uso: python -I scripts/docs_index.py --all --reset      (todas las fuentes locales + Node)
     python -I scripts/docs_index.py --python-stdlib | --godot | --dotnet | --rust | --node
     python -I scripts/docs_index.py --dir RUTA --lang LANG | --url URL --lang LANG
El índice vive en data/docs.sqlite. Sin embeddings a propósito: FTS5 no usa GPU, no compite por
VRAM con el modelo y es exacto con identificadores (`Node2D.look_at`), lo que más busca un modelo
de código. Cada fragmento lleva su lenguaje (python, javascript, csharp, rust, gdscript, godot,
godot-cs) para filtrar la búsqueda.
"""
import argparse
import ast
import glob
import html
import html.parser
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sysconfig
import urllib.request
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "docs.sqlite"
RAW = ROOT / "data" / "raw"
MAX = 4000
SKIP_DIRS = {"test", "tests", "idlelib", "lib2to3", "site-packages", "__pycache__", "turtledemo", "ensurepip"}
GODOT_MONO = pathlib.Path(os.environ.get("NGM_GODOT_DIR", "godot"))  # carpeta de Godot .NET que contiene GodotSharp/
DOTNET_PACKS = pathlib.Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "dotnet" / "packs" / "Microsoft.NETCore.App.Ref"


def connect():
    DB.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY, source TEXT, lang TEXT, title TEXT, body TEXT);
        CREATE INDEX IF NOT EXISTS docs_lang ON docs(lang);
        CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
            title, body, content='docs', content_rowid='id', tokenize="unicode61 tokenchars '_'");
        """
    )
    return con


def add(con, source, lang, title, body):
    body = re.sub(r"[ \t]+\n", "\n", body).strip()
    if not body:
        return
    for i in range(0, len(body), MAX):
        part = body[i : i + MAX]
        cur = con.execute("INSERT INTO docs(source,lang,title,body) VALUES(?,?,?,?)", (source, lang, title, part))
        con.execute("INSERT INTO docs_fts(rowid,title,body) VALUES(?,?,?)", (cur.lastrowid, title, part))


# ---------- Python ----------
def index_python_source(con, path, modname, source, lang="python"):
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
    except (SyntaxError, ValueError):
        return
    add(con, source, lang, modname, ast.get_docstring(tree) or "")

    def walk(node, prefix):
        for n in ast.iter_child_nodes(node):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not n.name.startswith("_"):
                name = f"{prefix}.{n.name}"
                doc = ast.get_docstring(n)
                if doc:
                    sig = "" if isinstance(n, ast.ClassDef) else f"def {n.name}({ast.unparse(n.args)})\n"
                    add(con, source, lang, name, sig + doc)
                if isinstance(n, ast.ClassDef):
                    walk(n, name)

    walk(tree, modname)


def index_stdlib(con):
    lib = pathlib.Path(sysconfig.get_paths()["stdlib"])
    for p in sorted(lib.rglob("*.py")):
        rel = p.relative_to(lib)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        parts = list(rel.with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        if parts:
            index_python_source(con, p, ".".join(parts), "python-stdlib")


# ---------- Godot (referencia de clases en rst + tutoriales) ----------
def rst_clean(t):
    t = re.sub(r"\|(?:bool|void|int|float|const|virtual|static|vararg|required|constructor|operator|deprecated|experimental|\w+)\|", "", t)
    t = re.sub(r":(?:ref|doc|class|method|member|param|constant|enum|meth|prop):`~?([^`<]*?)(?:\s*<[^>]*>)?`", r"\1", t)
    t = re.sub(r"\.\. (?:image|figure|note|warning|tip|seealso|only)::?[^\n]*", "", t)
    return re.sub(r"\n{3,}", "\n\n", t)


def index_godot(con):
    base = RAW / "godot-docs"
    if not base.exists():
        raise SystemExit("falta data/raw/godot-docs (git clone --depth 1 --branch 4.7 --sparse godot-docs)")
    anchor = re.compile(r"^\.\. _class_([@\w]+?)_(method|property|signal|constant|theme_\w+|annotation|constructor|operator|enum)_(\w+):\s*$", re.M)
    for p in sorted((base / "classes").glob("class_*.rst")):
        text = p.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"^\.\. _class_([@\w]+):", text, re.M)
        cls = m.group(1) if m else p.stem[6:]
        pieces = anchor.split(text)
        add(con, "godot-4.7", "godot", cls, rst_clean(pieces[0]))
        for i in range(1, len(pieces), 4):
            add(con, "godot-4.7", "godot", f"{cls}.{pieces[i + 2]}", rst_clean(pieces[i + 3]))
    for p in sorted((base / "tutorials" / "scripting").rglob("*.rst")) + sorted((base / "getting_started").rglob("*.rst")):
        rel = p.relative_to(base).as_posix()
        lang = "gdscript" if "/gdscript/" in rel else "csharp" if "/c_sharp/" in rel else "godot"
        add(con, "godot-4.7", lang, rel, rst_clean(p.read_text(encoding="utf-8", errors="ignore")))


# ---------- .NET / GodotSharp (XML de documentación) ----------
def xml_text(el):
    out = [el.text or ""]
    for c in el:
        if c.tag in {"see", "seealso"}:
            out.append((c.get("cref") or c.get("langword") or "").split(".")[-1].split(":")[-1])
            out.append(c.text or "")
        elif c.tag in {"paramref", "typeparamref"}:
            out.append(c.get("name") or "")
        else:
            out.append(xml_text(c))
        out.append(c.tail or "")
    return re.sub(r"\s+", " ", "".join(out)).strip()


def index_xmldoc(con, path, lang, source):
    for _, el in ET.iterparse(path):
        if el.tag != "member":
            continue
        name = el.get("name", "")
        parts = []
        for tag in ("summary", "typeparam", "param", "returns", "remarks", "exception"):
            for c in el.findall(tag):
                label = f"{tag} {c.get('name') or c.get('cref') or ''}".strip()
                parts.append(f"{label}: {xml_text(c)}")
        add(con, source, lang, name[2:] if name[1:2] == ":" else name, "\n".join(parts)[:1800])
        el.clear()


def index_dotnet(con):
    for pack in glob.glob(str(DOTNET_PACKS / "*" / "ref" / "net*" / "*.xml")):
        index_xmldoc(con, pack, "csharp", ".net")
    gs = GODOT_MONO / "GodotSharp" / "Api" / "Release" / "GodotSharp.xml"
    if gs.exists():
        index_xmldoc(con, gs, "godot-cs", "godotsharp-4.7")


# ---------- Rust (doc HTML instalada con rustup) ----------
class _Main(html.parser.HTMLParser):
    BLOCK = {"div", "p", "h1", "h2", "h3", "h4", "h5", "section", "li", "pre", "tr", "br"}
    SKIP = {"script", "style", "nav", "button", "svg", "rustdoc-toolbar"}

    def __init__(self):
        super().__init__()
        self.out, self.in_main, self.skip = [], 0, 0

    def handle_starttag(self, tag, attrs):
        if tag == "main":
            self.in_main += 1
        if tag in self.SKIP:
            self.skip += 1
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag == "main":
            self.in_main -= 1
        if tag in self.SKIP and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if self.in_main and not self.skip:
            self.out.append(data)


def index_rust(con):
    root = pathlib.Path.home() / ".rustup" / "toolchains" / "stable-x86_64-pc-windows-msvc" / "share" / "doc" / "rust" / "html"
    for p in sorted((root / "std").rglob("*.html")):
        if p.name in {"all.html", "sidebar-items.html"} or p.name.startswith("sidebar"):
            continue
        rel = p.relative_to(root).with_suffix("")
        parts = list(rel.parts)
        if parts[-1] == "index":
            parts.pop()
        else:
            parts[-1] = parts[-1].split(".", 1)[-1]
        title = "::".join(parts)
        parser = _Main()
        parser.feed(p.read_text(encoding="utf-8", errors="ignore"))
        add(con, "rust-std", "rust", title, html.unescape(re.sub(r"\n\s*\n+", "\n", "".join(parser.out))))


# ---------- Node.js ----------
def index_node(con):
    cache = RAW / "node-all.json"
    if not cache.exists():
        RAW.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen("https://nodejs.org/api/all.json", timeout=60) as r:
            cache.write_bytes(r.read())
    data = json.loads(cache.read_text(encoding="utf-8"))
    strip = lambda s: html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</(p|li|pre|h\d)>", "\n", s or "")))

    def walk(node, prefix):
        for key in ("modules", "classes", "methods", "properties", "events", "globals", "miscs", "vars", "ctors"):
            for n in node.get(key, []) or []:
                title = (n.get("textRaw") or n.get("name") or "").strip()
                name = f"{prefix}.{n.get('name')}" if prefix and n.get("name") else title
                add(con, "node-api", "javascript", title if not prefix else f"{prefix} :: {title}", strip(n.get("desc")))
                walk(n, name if key in {"modules", "classes", "globals"} else prefix or name)

    walk(data, "")


# ---------- Directorios / URL genéricos ----------
LANG_BY_SUFFIX = {".py": "python", ".gd": "gdscript", ".cs": "csharp", ".rs": "rust", ".js": "javascript", ".ts": "javascript"}


def index_dir(con, root, lang):
    root = pathlib.Path(root)
    for p in sorted(root.rglob("*")):
        if not p.is_file() or any(part in SKIP_DIRS | {".git", "node_modules"} for part in p.parts):
            continue
        if p.suffix == ".py":
            index_python_source(con, p, p.stem, str(root), lang or "python")
        elif p.suffix in {".md", ".rst", ".txt"} or (lang and p.suffix in LANG_BY_SUFFIX):
            add(con, str(root), lang or LANG_BY_SUFFIX.get(p.suffix, "text"), p.relative_to(root).as_posix(),
                p.read_text(encoding="utf-8", errors="ignore"))


class _Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in {"script", "style", "nav", "footer"}

    def handle_endtag(self, tag):
        self.skip -= tag in {"script", "style", "nav", "footer"} and self.skip > 0

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.out.append(data.strip())


def index_url(con, url, lang):
    if not url.startswith("https://"):
        raise ValueError("solo https")
    with urllib.request.urlopen(url, timeout=30) as r:
        raw = r.read(3_000_000).decode("utf-8", errors="ignore")
    parser = _Text()
    parser.feed(raw)
    add(con, url, lang or "text", url, re.sub(r"\n{3,}", "\n\n", "\n".join(parser.out)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--python-stdlib", action="store_true")
    ap.add_argument("--godot", action="store_true")
    ap.add_argument("--dotnet", action="store_true")
    ap.add_argument("--rust", action="store_true")
    ap.add_argument("--node", action="store_true")
    ap.add_argument("--dir", action="append", default=[])
    ap.add_argument("--url", action="append", default=[])
    ap.add_argument("--lang")
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args()
    if a.reset and DB.exists():
        DB.unlink()
    con = connect()
    for flag, fn in (("python_stdlib", index_stdlib), ("godot", index_godot), ("dotnet", index_dotnet), ("rust", index_rust), ("node", index_node)):
        if a.all or getattr(a, flag):
            fn(con)
            con.commit()
            print(flag, "ok", flush=True)
    for d in a.dir:
        index_dir(con, d, a.lang)
    for u in a.url:
        index_url(con, u, a.lang)
    con.commit()
    for lang, n in con.execute("SELECT lang, COUNT(*) FROM docs GROUP BY lang ORDER BY 2 DESC"):
        print(f"  {lang:10} {n}")
    print(f"total en {DB} ({DB.stat().st_size / 2**20:.0f} MB)")
