"""Documentation-grounded repair: turns a compiler/runtime error into hints about the real API.

A 7B does not ask for documentation on its own (0 searches in 50 tasks), so the system looks it up
by itself: from the error message it takes the type and member that do not exist, and searches the
index for the most similar real members. It does not depend on the model or on specific tasks.
"""
import difflib
import pathlib
import re
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cards  # noqa: E402
import docs_mcp  # noqa: E402

DB = docs_mcp.DB
GROUPS = docs_mcp.GROUPS

# (regex, groups) -> the order of the groups says which is which (type, member); None = not applicable
MISSING = [
    (r"'([\w.]+)' does not contain a definition for '(\w+)'", ("type", "member")),
    (r'Cannot find member "(\w+)" in base "(\w+)"', ("member", "type")),
    (r'Function "(\w+)\(\)" not found in base (\w+)', ("member", "type")),
    (r"module '([\w.]+)' has no attribute '(\w+)'", ("type", "member")),
    (r"'(\w+)' object has no attribute '(\w+)'", ("type", "member")),
    (r"no method named `(\w+)` found for .*?`([\w:<>]+)`", ("member", "type")),
]
UNDECLARED = [r'Identifier "(\w+)" not declared', r"cannot find (?:function|value|type) `(\w+)`", r"name '(\w+)' is not defined", r"The name '(\w+)' does not exist"]


def _titles(like, lang):
    langs = GROUPS.get(lang, [lang])
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    q = f"SELECT title FROM docs WHERE lang IN ({','.join('?' * len(langs))}) AND ("
    q += " OR ".join("title LIKE ?" for _ in like) + ")"
    rows = con.execute(q + " LIMIT 4000", (*langs, *like)).fetchall()
    return [r[0] for r in rows]


def _member_names(typ, lang):
    typ = typ.split(".")[-1]
    names = {}
    for t in _titles([f"{typ}.%", f"%.{typ}.%"], lang):
        m = re.search(rf"(?:^|\.){re.escape(typ)}\.(?:MethodName\.|PropertyName\.|SignalName\.)?([A-Za-z_]\w*)", t)
        if m and not m.group(1).startswith(("MethodName", "PropertyName", "SignalName")):
            names.setdefault(m.group(1), t)
    return names


def hint(lang, code, out):
    """Text with API hints for the next attempt, or '' if the error gives rise to none."""
    out = out or ""
    notes = list(cards.advice(lang, out))
    for rx, order in MISSING:
        for m in re.finditer(rx, out):
            g = dict(zip(order, m.groups()))
            typ, member = g["type"], g["member"]
            names = _member_names(typ, lang)
            if names:
                low = {n.lower(): n for n in names}
                close = difflib.get_close_matches(member.lower(), list(low), n=6, cutoff=0.3)
                sims = [low[c] for c in close] or sorted(names)[:10]
                sig = [names[n] for n in sims[:3]]
                notes.append(f"`{typ}` has no `{member}`. Similar real members: {', '.join(sims)}. Signatures: {'; '.join(sig)}")
            else:
                r = docs_mcp.search(f"{typ} {member}", 2, lang)
                if not r.startswith("No results"):
                    notes.append(f"`{typ}.{member}` does not exist. Related documentation:\n{r[:500]}")
    for rx in UNDECLARED:
        for m in re.finditer(rx, out):
            ident = m.group(1)
            used = sorted(set(re.findall(rf"\b{re.escape(ident)}\.(\w+)", code)))
            glob = [u for u in used if _titles([f"@GlobalScope.{u}"], "gdscript")] if lang == "gdscript" else []
            if glob:
                notes.append(f"`{ident}` does not exist in GDScript; {', '.join(glob)} are GLOBAL functions/constants: use them directly without a prefix (e.g. `{glob[0]}`).")
            else:
                r = docs_mcp.search(ident, 2, lang)
                if not r.startswith("No results"):
                    notes.append(f"`{ident}` is not declared. Related documentation:\n{r[:400]}")
    return "\n".join(dict.fromkeys(notes))[:1800]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(hint("csharp", "", "Program.cs(15,33): error CS0117: 'Mathf' does not contain a definition for 'Deg2Rad'"))
    print(hint("gdscript", "var x = Math.cos(1) + Math.PI", 'Parse Error: Identifier "Math" not declared in the current scope.'))
    print(hint("gdscript", "", 'Parse Error: Cannot find member "reversed" in base "String".'))
