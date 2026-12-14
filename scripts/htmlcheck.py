"""HTML page verifier for the agent: loads the page in headless Chrome, uses it a bit and
checks what the task itself requires (ids, classes, attributes, title, colors, prohibitions).

It does not know the evaluation tests: everything comes from the task text. Returns (ok, report).
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

CHROME = os.environ.get("NGM_CHROME") or shutil.which("chrome") or shutil.which("google-chrome") or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

PROBE = r"""<script id="__probe">
window.__errs = [];
window.addEventListener('error', e => window.__errs.push(String(e.message)));
window.addEventListener('unhandledrejection', e => window.__errs.push('rejected promise: ' + e.reason));
</script>"""

SMOKE = r"""<script id="__smoke">
window.addEventListener('load', () => setTimeout(() => {
  const CFG = __CFG__, need = CFG.need;
  const snap = () => document.body.innerText + '|' + [...document.querySelectorAll('*')].map(e => e.className).join(',');
  const live = () => CFG.live.map(i => (document.getElementById(i) || {}).textContent);
  const eff = [];
  const $$ = s => [...document.querySelectorAll(s)];
  const key = (el, t) => el.dispatchEvent(new KeyboardEvent(t, {key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true}));
  const out = {errs: window.__errs || [], title: document.title, missing: [], eff};
  for (const g of CFG.globals) { try { if (g.split('.').reduce((o, k) => o == null ? undefined : o[k], window) === undefined) out.missing.push({sel: g, why: 'the property window.' + g + ' that the task asks for'}); } catch (e) { out.missing.push({sel: g, why: 'window.' + g}); } }
  try {
    const inp = $$('input[type=text], input:not([type]), textarea')[0];
    const btns = $$('button, input[type=button], input[type=submit]');
    const addBtn = btns.find(b => /add|create|new/i.test(b.textContent + b.value + b.id)) || btns[0];
    if (inp) {
      let a = snap(), l = live();
      inp.value = 'task one'; addBtn && addBtn.click();
      if (snap() === a) eff.push('Typing text and pressing the add button changes nothing on the page: the button does nothing (is its addEventListener missing?).');
      else if (live().some((x, i) => x === l[i])) eff.push('After adding a task, an element that must update on every change (' + CFG.live.join(', ') + ') does not change.');
      inp.value = 'task two'; addBtn && addBtn.click();
      a = snap(); l = live();
      inp.value = 'task three'; key(inp, 'keydown'); key(inp, 'keypress'); key(inp, 'keyup');
      if (CFG.enter && snap() === a) eff.push('Pressing Enter in the text field changes nothing on the page.');
      else if (CFG.enter && live().some((x, i) => x === l[i])) eff.push('After adding with Enter, an element that must update on every change (' + CFG.live.join(', ') + ') does not change.');
    }
    const cbs = $$('input[type=checkbox]');
    if (cbs[0]) {
      const a = snap(), l = live();
      cbs[0].click();
      if (snap() === a) eff.push('Checking a checkbox changes nothing on the page (neither class nor counter).');
      else if (live().some((x, i) => x === l[i])) eff.push('When checking a checkbox, an element that must update on every change (' + CFG.live.join(', ') + ') does not change.');
    }
    cbs.slice(1, 2).forEach(c => c.click());
    $$('[data-filter], [data-tab]').forEach(b => b.click());
  } catch (e) { out.errs.push('during the usage test: ' + e.message); }
  for (const n of need) { try { if (!document.querySelector(n.sel)) out.missing.push(n); } catch (e) { out.missing.push(n); } }
  const finish = () => { const pre = document.createElement('pre'); pre.id = '__chk'; pre.style.display = 'none'; pre.textContent = JSON.stringify(out); document.body.appendChild(pre); };
  const cv = document.querySelector('canvas');
  if (cv && CFG.keys) {
    let before = ''; try { before = cv.toDataURL(); } catch (e) {}
    const kd = k => { const o = {key: k, code: k, bubbles: true}; document.dispatchEvent(new KeyboardEvent('keydown', o)); window.dispatchEvent(new KeyboardEvent('keydown', o)); };
    kd('ArrowRight'); kd('ArrowDown');
    setTimeout(() => { try { if (cv.toDataURL() === before) out.eff.push('After pressing the arrows and waiting almost a second, the canvas has not changed: the snake does not move or is not redrawn.'); } catch (e) {} finish(); }, 900);
  } else { finish(); }
}, 300));
</script>"""


def requirements(task):
    """What the task requires, extracted with regular expressions (without code examples)."""
    text = re.sub(r"```.*?```", " ", task, flags=re.S)
    need, seen = [], set()

    def add(sel, why):
        if sel not in seen:
            seen.add(sel)
            need.append({"sel": sel, "why": why})
    for i in re.findall(r'\bid="([\w-]+)"', text):
        add(f"#{i}", f'an element with id="{i}"')
    for c in re.findall(r'\bclass="([\w-]+)"', text) + re.findall(r'class "([\w-]+)"', text):
        add(f".{c}", f'an element with the class "{c}" (after adding elements, checking them and using the filters)')
    for a, v in re.findall(r'\b(data-[\w-]+)="([\w-]+)"', text):
        add(f'[{a}="{v}"]', f'an element with {a}="{v}"')
    m = re.search(r"<title>[^:\n]*:\s*([^\n]+)", text)
    title = m.group(1).strip().strip("`.") if m else None
    swapped = {a.lower() for a in re.findall(r"changes from (#[0-9a-fA-F]{6}) to ", text)}
    hexes = [h for h in dict.fromkeys(re.findall(r"#[0-9a-fA-F]{6}\b", text)) if h.lower() not in swapped]
    live = []
    for sent in re.split(r"(?<=[.;])\s", text):
        if re.search(r"updated on every change|updates on every", sent, re.I):
            live += re.findall(r'\bid="([\w-]+)"', sent)
    kw = [k for k in ("line-through", "display: none", "accent-color") if re.search(re.escape(k), text, re.I)]
    globals_ = [g for g in dict.fromkeys(re.findall(r"`(game(?:\.\w+)?)`", text))]
    rules = {
        "globals": globals_,
        "keys": bool(re.search(r"arrow", text, re.I)),
        "live": live,
        "enter": bool(re.search(r"pressing enter|enter key|with enter", text, re.I)),
        "keywords": kw,
        "innerHTML": bool(re.search(r"(?:do not|don't) use innerhtml", text, re.I)),
        "inline": bool(re.search(r"no inline attributes|no onclick", text, re.I)),
        "external": bool(re.search(r"no https?|no libraries", text, re.I)),
        "one_script": bool(re.search(r"a single `?<script>", text, re.I)),
    }
    return need, title, hexes, rules


def check(code, task):
    need, title, hexes, rules = requirements(task)
    problems = []
    low = code.lower()
    if rules["innerHTML"] and "innerhtml" in low:
        problems.append("You use innerHTML and the task forbids it: create the nodes with document.createElement and textContent.")
    if rules["inline"] and re.search(r"\son\w+\s*=", low):
        problems.append("There are inline attributes (onclick=...) and the task forbids them: use addEventListener.")
    if rules["external"] and re.search(r"https?://", low):
        problems.append("There are external resources or URLs and the task forbids them.")
    if rules["one_script"] and len(re.findall(r"<script\b", low)) != 1:
        problems.append(f"The task asks for a single <script> and there are{len(re.findall(r'<script\b', low))}.")
    forms = {"display: none": r"display\s*[:=][^;\n]*none"}  # CSS or JS (style.display = 'none') are equally valid
    for k in rules["keywords"]:
        if not re.search(forms.get(k, re.escape(k)), low):
            problems.append(f"The task mentions `{k}` and it does not appear in your code.")
    for h in hexes:
        if h.lower() not in low:
            problems.append(f"The color {h} from the task does not appear in the code.")
    work = pathlib.Path(tempfile.mkdtemp(prefix="htmlchk_"))
    try:
        page = code
        smoke = SMOKE.replace("__CFG__", json.dumps({"need": need, "live": rules["live"], "enter": rules["enter"], "globals": rules["globals"], "keys": rules["keys"]}))
        if re.search(r"<head[^>]*>", page, re.I):
            page = re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + PROBE, page, count=1, flags=re.I)
        else:
            page = PROBE + page
        page = re.sub(r"</body>", lambda m: smoke + "</body>", page, count=1, flags=re.I) if re.search(r"</body>", page, re.I) else page + smoke
        f = work / "p.html"
        f.write_text(page, encoding="utf-8")
        prof = work / "prof"
        r = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={prof}", "--virtual-time-budget=7000",
                            "--allow-file-access-from-files", "--dump-dom", f.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=90, creationflags=NOWIN)
        m = re.search(r'<pre id="__chk"[^>]*>(.*?)</pre>', r.stdout, re.S)
        if not m:
            return False, "The page did not finish loading or its JavaScript broke before the end (nothing could be checked)."
        res = json.loads(re.sub(r"&quot;", '"', re.sub(r"&amp;", "&", m.group(1))))
    except subprocess.TimeoutExpired:
        return False, "The page did not finish loading (infinite loop?)."
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if title is not None and res["title"].strip() != title:
        problems.append(f'The <title> must be exactly "{title}" and it is "{res["title"]}".')
    for e in res["errs"][:4]:
        problems.append(f"JavaScript error:{e}")
    for e in res.get("eff", []):
        problems.append(e)
    for n in res["missing"]:
        problems.append(f'Missing {n["why"]}.')
    return (not problems), ("\n".join(f"- {p}" for p in problems) if problems else "ok")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    task = pathlib.Path(sys.argv[2]).read_text(encoding="utf-8")
    ok, rep = check(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"), task)
    print(ok, "\n" + rep)
