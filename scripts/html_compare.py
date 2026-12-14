"""Compare two models building an HTML page with exact requirements, and verify it in headless Chrome.

Usage: python -I scripts/html_compare.py <label> [--moe]
Starts its own llama-server (7B with drafter, or --moe), asks for the page, asks for a change to it and
runs behaviour tests inside the page (DOM, events, localStorage). Saves to data/html/<label>/.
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

SPEC1 = """Write ONE web page in a single HTML file (HTML + CSS + JS inside the same file). It is a to-do list. Meet these requirements EXACTLY:

1. `<title>`, exactly: Task Panel
2. `body` background #0f1318 and text #e8edf2. Accent color #4da3ff (buttons and checked checkbox).
3. An `<input type="text">` with id="new" and a button with id="add" and text "Add".
4. A list `<ul id="list">`. Each task is an `<li>` with: a checkbox `<input type="checkbox">`, a `<span class="text">` with the text and a button `<button class="delete">` with the text "✕".
5. Add with the button or by pressing Enter in the input. If the text is empty or only spaces, NOTHING is added. After adding, the input is empty.
6. A `<span id="counter">` that always shows "Pending: N" (N = unchecked tasks), updated on every change.
7. When a task is checked, its `<li>` receives the class "done" and its text is shown struck through (line-through).
8. Three filter buttons with the attribute data-filter="all", data-filter="pending" and data-filter="done". The active filter has the class "active". The `<li>` elements that do not match the filter are hidden (display: none).
9. The "✕" button deletes that task.
10. Tasks are saved in localStorage under the key "tasks-v1" as JSON (array of objects with the properties "text" and "done") and are loaded when the page opens.
11. A single `<script>` at the end of the body. No inline attributes (no onclick=). No libraries or external resources (no http:// or https://). Do not use innerHTML.

Return ONLY the complete code in an ```html block, without explanations."""

SPEC2 = """Modify the previous page and return it COMPLETE in a single ```html block (no explanations). Changes:

A. The accent color changes from #4da3ff to #3ecf8e everywhere.
B. Add a button with id="clear" and text "Clear done" that deletes all checked tasks (and updates the counter and storage).
C. The counter text becomes "Pending: N of T" (T = total tasks).
D. Everything else must still meet the original requirements, without changing ids, classes or the localStorage key."""

TEST_JS = r"""
<script id="__t">
window.addEventListener('load', () => setTimeout(() => {
  const R = [], ok = (n, f) => { try { R.push([n, !!f()]); } catch (e) { R.push([n, false]); } };
  const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
  const vis = el => el.offsetParent !== null && getComputedStyle(el).display !== 'none';
  const ev = (el, t, k) => el.dispatchEvent(new KeyboardEvent(t, {key: k, code: k, keyCode: 13, which: 13, bubbles: true}));
  const add = t => { $('#new').value = t; $('#add').click(); };
  const cnt = () => $('#counter').textContent.trim();
  ok('title', () => document.title === 'Task Panel');
  ok('body background', () => getComputedStyle(document.body).backgroundColor === 'rgb(15, 19, 24)');
  ok('text color', () => getComputedStyle(document.body).color === 'rgb(232, 237, 242)');
  ok('input and button', () => $('#new').type === 'text' && $('#add').textContent.trim() === 'Add');
  ok('initial counter', () => /^Pending: 0/.test(cnt()));
  add('Buy bread');
  ok('add with button', () => $$('#list li').length === 1);
  ok('li structure', () => { const l = $('#list li'); return l.querySelector('input[type=checkbox]') && l.querySelector('span.text').textContent.trim() === 'Buy bread' && l.querySelector('button.delete').textContent.trim() === '✕'; });
  ok('input empty after adding', () => $('#new').value === '');
  $('#new').value = 'Call Anna'; ev($('#new'), 'keydown', 'Enter'); ev($('#new'), 'keypress', 'Enter'); ev($('#new'), 'keyup', 'Enter');
  ok('enter adds exactly one', () => $$('#list li').length === 2);
  add('   '); add('');
  ok('empty does not add', () => $$('#list li').length === 2);
  ok('counter 2', () => /^Pending: 2/.test(cnt()));
  const cb = $$('#list li input[type=checkbox]')[0]; cb.click();
  ok('done class', () => $$('#list li')[0].classList.contains('done'));
  ok('struck through', () => { const li = $$('#list li')[0]; return getComputedStyle(li).textDecorationLine.includes('line-through') || getComputedStyle(li.querySelector('.text')).textDecorationLine.includes('line-through'); });
  ok('counter 1', () => /^Pending: 1/.test(cnt()));
  ok('filters exist', () => ['all', 'pending', 'done'].every(f => $('[data-filter="' + f + '"]')));
  $('[data-filter="done"]').click();
  const shown = () => $$('#list li').filter(vis).map(l => (l.querySelector('.text') || l).textContent.trim());
  ok('done filter', () => JSON.stringify(shown()) === '["Buy bread"]');
  ok('active class', () => $('[data-filter="done"]').classList.contains('active') && !$('[data-filter="all"]').classList.contains('active'));
  $('[data-filter="pending"]').click();
  ok('pending filter', () => JSON.stringify(shown()) === '["Call Anna"]');
  $('[data-filter="all"]').click();
  ok('all filter', () => shown().length === 2);
  ok('filter hides with display:none (literal)', () => { $('[data-filter="done"]').click(); const r = $$('#list li').length === 2; $('[data-filter="all"]').click(); return r; });
  ok('localStorage format', () => { const j = JSON.parse(localStorage.getItem('tasks-v1')); return Array.isArray(j) && j.length === 2 && j[0].text === 'Buy bread' && j[0].done === true && j[1].done === false; });
  ok('accent 1', () => getComputedStyle($('#add')).backgroundColor === 'rgb(77, 163, 255)' || getComputedStyle($('#add')).borderColor === 'rgb(77, 163, 255)' || getComputedStyle($('#add')).color === 'rgb(77, 163, 255)');
  ok('accent 2 (v2)', () => getComputedStyle($('#add')).backgroundColor === 'rgb(62, 207, 142)' || getComputedStyle($('#add')).borderColor === 'rgb(62, 207, 142)' || getComputedStyle($('#add')).color === 'rgb(62, 207, 142)');
  ok('clear exists (v2)', () => $('#clear') && $('#clear').textContent.trim() === 'Clear done');
  ok('counter T (v2)', () => /^Pending: 1 of 2$/.test(cnt()));
  if ($('#clear')) { $('#clear').click(); }
  ok('clear removes done (v2)', () => shown().length === 1 && shown()[0] === 'Call Anna');
  ok('delete', () => { const n = $$('#list li').length; $('#list li button.delete').click(); return $$('#list li').length === n - 1; });
  ['Check email', 'Study GDScript', 'Exercise'].forEach(add);
  $$('#list li input[type=checkbox]')[1] && $$('#list li input[type=checkbox]')[1].click();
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
        ("a single <script>", len(re.findall(r"<script\b", low)) == 1),
        ("no inline on* attributes", not re.search(r"\son\w+\s*=", low)),
        ("no external resources", not re.search(r"https?://", low)),
        ("no innerHTML", "innerhtml" not in low),
        ("single file (no <link>)", "<link" not in low),
    ]


def chrome(html_path, shot=None):
    """Load the page with the injected tests; return (results, screenshot path)."""
    def base_for(tag):  # fresh profile on every load: the localStorage of one run must not reach the next one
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
            rows = [(n, ok) for n, ok in rows if n != "accent 1"]
        info[v] = {"dom_tests": rows, "static_checks": st, "runs": res is not None, "filter_display_none": literal[0] if literal else None,
                   "passed": sum(ok for _, ok in rows) + sum(ok for _, ok in st), "total": len(rows) + len(st)}
    (out / "result.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    for v in ("v1", "v2"):
        d = info[v]
        print(f"{label} {v}: {d['passed']}/{d['total']}  (filter with display:none: {d['filter_display_none']})")
        for n, ok in d["dom_tests"] + d["static_checks"]:
            if not ok:
                print(f"   FAIL:{n}")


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
        # v1: the tests marked (v2) are not required; v2: all of them are
        rows = [(n, ok) for n, ok in (res or []) if "(literal)" not in n and (v == "v2" or "(v2)" not in n)]
        if v == "v2":
            rows = [(n, ok) for n, ok in rows if n != "accent 1"]
        info[v] = {"dom_tests": rows, "static_checks": st, "runs": res is not None, "filter_display_none": literal[0] if literal else None,
                   "passed": sum(ok for _, ok in rows) + sum(ok for _, ok in st), "total": len(rows) + len(st)}
    (out / "result.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    for v in ("v1", "v2"):
        d = info[v]
        print(f"{label} {v}: {d['passed']}/{d['total']}  (runs: {d['runs']})")
        for n, ok in d["dom_tests"] + d["static_checks"]:
            if not ok:
                print(f"   FAIL:{n}")
    print(f"{label}: tokens {info['tokens']}, seconds {info['seconds']}, tok/s {info['tok_s']}")


if __name__ == "__main__":
    main()
