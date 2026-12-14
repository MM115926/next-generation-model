"""Snake game in HTML: the bare model (first attempt) against the agent with verification.

Usage: python -I scripts/snake_eval.py <label> [--moe] [--steps 6]
Scores with behaviour tests the agent does not see: they drive the game by calling game.step()
(without depending on timers) and read canvas pixels. Saves everything to data/html/<label>/.
"""
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")
import agent as ag  # noqa: E402
import html_compare as hc  # noqa: E402

ROOT, PORT = hc.ROOT, hc.PORT

SPEC1 = """Write the snake game in ONE single HTML file (HTML + CSS + JS inside). Meet these requirements EXACTLY:

1. `<title>`, exactly: Snake
2. A `<canvas id="board">` of 400x400 pixels (width and height attributes). Grid of 20x20 cells of 20 px. Canvas background #0f1318, snake #3ecf8e, food #ff5d5d. Each occupied cell is painted by filling almost the whole cell (the center of the cell must have that color).
3. A `<div id="score">` that always shows "Score: N". A `<div id="message">` hidden (display: none) except when the game ends, which shows "Game over". A `<button id="restart">` with the text "Restart".
4. Expose the state in a global object `window.game` with these plain properties (the game reads and writes them on every step, not copies):
   - `snake`: array of objects {x, y} in cells (0 to 19), with the HEAD at index 0.
   - `food`: object {x, y}.
   - `direction`: "right", "left", "up" or "down".
   - `state`: "waiting", "playing", "paused" or "over".
   - `score`: integer.
   - `step()`: function that advances the game ONE step (one tick).
5. Initial state: snake of 3 cells [{x:10,y:10},{x:9,y:10},{x:8,y:10}], direction "right", state "waiting" (it does not move until the player presses a direction key or Space), score 0.
6. Controls: arrow keys and W A S D (upper or lower case) change `direction`; in the "waiting" state the first direction pressed changes the state to "playing". Turning 180 degrees is not allowed (when going up, ignore "down"). Space toggles between "playing" and "paused". The R key restarts the game (same as the #restart button): initial state of point 5.
7. `game.step()` only advances if the state is "playing": it moves the head one cell in `direction`. If the new head matches `game.food`: the snake grows one cell (the tail is not removed), `score` goes up by 10, and the food moves to a random free cell (not occupied by the snake). Otherwise, the tail advances.
8. If the head leaves the board or hits the body, `state` becomes "over" and the message "Game over" is shown. With the state "over", `step()` does nothing.
9. While the state is "playing", a `setInterval` of 150 ms calls `step()`. Redraw the canvas after every state change.
10. A single `<script>`. No libraries or external resources (no http:// or https://). No inline attributes (no onclick=).

Return ONLY the complete code in an ```html block, without explanations."""

SPEC2 = """Modify your game and return it COMPLETE in a single ```html block (no explanations). Changes:

A. `game.interval` (numeric property, milliseconds between steps) is 150 at the start and goes down by 10 every 5 foods eaten in the game (minimum 60); the timer uses the current value.
B. The best score is saved in localStorage under the key "snake-best" (only the number, as text) when the game ends and it beats the saved one, and it is always shown in a `<div id="best">` as "Best: N" (0 if there is none).
C. The P key toggles between "playing" and "paused", the same as Space.
D. Everything else must still meet the original requirements, without changing ids, property names or keys."""

TEST = r"""
<script id="__t">
window.addEventListener('load', () => setTimeout(() => {
  const R = [], ok = (n, f) => { try { R.push([n, !!f()]); } catch (e) { R.push([n, false]); } };
  const $ = s => document.querySelector(s);
  const vis = el => !!el && el.offsetParent !== null && getComputedStyle(el).display !== 'none';
  const txt = s => ($(s) ? $(s).textContent.trim() : null);
  const codes = {' ': 'Space', ArrowUp: 'ArrowUp', ArrowDown: 'ArrowDown', ArrowLeft: 'ArrowLeft', ArrowRight: 'ArrowRight'};
  const press = k => { const o = {key: k, code: codes[k] || (k.length === 1 ? 'Key' + k.toUpperCase() : k), bubbles: true}; document.dispatchEvent(new KeyboardEvent('keydown', o)); };
  const J = () => window.game;
  const cells = () => J().snake.map(s => s.x + ',' + s.y).join(' ');
  const food = (x, y) => { J().food = {x, y}; };
  const pix = (cx, cy) => { const d = $('#board').getContext('2d').getImageData(cx * 20 + 10, cy * 20 + 10, 1, 1).data; return [d[0], d[1], d[2]].join(','); };

  ok('title', () => document.title === 'Snake');
  ok('canvas 400x400', () => $('#board').tagName === 'CANVAS' && $('#board').width === 400 && $('#board').height === 400);
  ok('window.game complete', () => J() && Array.isArray(J().snake) && J().food && typeof J().step === 'function' && 'direction' in J() && 'state' in J() && 'score' in J());
  ok('initial state', () => cells() === '10,10 9,10 8,10' && J().direction === 'right' && J().state === 'waiting' && J().score === 0);
  ok('score text', () => txt('#score') === 'Score: 0');
  ok('message hidden at start', () => !!$('#message') && !vis($('#message')));
  ok('restart button', () => $('#restart') && $('#restart').textContent.trim() === 'Restart');
  press('ArrowUp');
  ok('first arrow: playing and up', () => J().direction === 'up' && J().state === 'playing');
  J().step();
  ok('step moves the head', () => cells() === '10,9 10,10 9,10');
  press('ArrowDown');
  ok('no 180-degree turn', () => J().direction === 'up');
  press('a'); const left = J().direction; press('W'); const up = J().direction;
  ok('WASD (a=left, W=up)', () => left === 'left' && up === 'up');
  food(10, 8); J().step();
  ok('eat: grows 1', () => J().snake.length === 4 && cells().startsWith('10,8 10,9'));
  ok('eat: +10 score and text', () => J().score === 10 && txt('#score') === 'Score: 10');
  ok('new food valid and free', () => { const c = J().food; return !(c.x === 10 && c.y === 8) && c.x >= 0 && c.x < 20 && c.y >= 0 && c.y < 20 && !J().snake.some(s => s.x === c.x && s.y === c.y); });
  food(0, 19);
  for (let i = 0; i < 30 && J().state !== 'over'; i++) J().step();
  ok('wall: game over', () => J().state === 'over');
  ok('Game over message visible', () => vis($('#message')) && /Game over/.test(txt('#message')));
  const frozen = cells(); J().step();
  ok('over: step does nothing', () => cells() === frozen);
  ok('(v2) best score saved = 10', () => localStorage.getItem('snake-best') === '10' && txt('#best') === 'Best: 10');
  press('r');
  ok('R restarts', () => cells() === '10,10 9,10 8,10' && J().state === 'waiting' && J().score === 0 && J().direction === 'right' && txt('#score') === 'Score: 0' && !vis($('#message')));
  press('ArrowRight');
  for (const x of [11, 12, 13, 14]) { food(x, 10); J().step(); }
  ok('eat 4 in a row', () => J().snake.length === 7 && J().score === 40);
  ok('(v2) interval after 4 foods = 150', () => J().interval === 150);
  press('ArrowDown'); J().step(); press('ArrowLeft'); J().step(); press('ArrowUp'); J().step();
  ok('hits itself', () => J().state === 'over');
  ok('(v2) best score = 40', () => localStorage.getItem('snake-best') === '40' && txt('#best') === 'Best: 40');
  $('#restart').click();
  ok('Restart button', () => cells() === '10,10 9,10 8,10' && J().state === 'waiting' && !vis($('#message')));
  press('ArrowRight');
  for (let x = 11; x <= 15; x++) { food(x, 10); J().step(); }
  ok('(v2) interval drops to 140 after 5 foods', () => J().interval === 140);
  press('r');
  ok('(v2) interval back to 150 on restart', () => J().interval === 150);
  press('ArrowRight'); press('p');
  ok('(v2) P pauses', () => J().state === 'paused');
  press('p');
  ok('(v2) P resumes', () => J().state === 'playing');
  press(' ');
  ok('Space pauses', () => J().state === 'paused');
  press(' ');
  ok('Space resumes', () => J().state === 'playing');
  const h0 = J().snake[0].x;
  setTimeout(() => {
    ok('moves on its own (>=3 cells in 0.8 s)', () => J().state === 'playing' && J().snake[0].x - h0 >= 3);
    ok('head pixel #3ecf8e', () => pix(J().snake[0].x, J().snake[0].y) === '62,207,142');
    ok('tail pixel #3ecf8e', () => { const t = J().snake[J().snake.length - 1]; return pix(t.x, t.y) === '62,207,142'; });
    ok('food pixel #ff5d5d', () => pix(J().food.x, J().food.y) === '255,93,93');
    ok('background #0f1318 (pixel or canvas CSS)', () => { const free = [[0, 0], [19, 0], [0, 19], [19, 19], [0, 10]].find(([x, y]) => !J().snake.some(s => s.x === x && s.y === y) && !(J().food.x === x && J().food.y === y)); const d = $('#board').getContext('2d').getImageData(free[0] * 20 + 10, free[1] * 20 + 10, 1, 1).data; if (d[3] === 255) return d[0] === 15 && d[1] === 19 && d[2] === 24; let e = $('#board'); while (e) { const c = getComputedStyle(e).backgroundColor; if (c !== 'rgba(0, 0, 0, 0)' && c !== 'transparent') return c === 'rgb(15, 19, 24)'; e = e.parentElement; } return false; });
    const out = document.createElement('pre'); out.id = '__res'; out.style.display = 'none'; out.textContent = JSON.stringify(R); document.body.appendChild(out);
  }, 800);
}, 400));
</script>"""


def chrome_run(html_path, shot=None):
    import shutil
    def base_for(tag):
        prof = ROOT / "tools" / f"chrome_prof_snake_{tag}"
        shutil.rmtree(prof, ignore_errors=True)
        return [hc.CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={prof}", "--virtual-time-budget=9000", "--allow-file-access-from-files"]
    dom = subprocess.run(base_for("dom") + ["--dump-dom", html_path.as_uri()], capture_output=True, text=True, encoding="utf-8", timeout=120, creationflags=hc.NOWIN).stdout
    m = re.search(r'<pre id="__res"[^>]*>(.*?)</pre>', dom, re.S)
    res = json.loads(re.sub(r"&amp;", "&", re.sub(r"&quot;", '"', m.group(1)))) if m else None
    if shot:
        subprocess.run(base_for("shot") + ["--hide-scrollbars", "--window-size=460,560", f"--screenshot={shot}", html_path.as_uri()], capture_output=True, timeout=120, creationflags=hc.NOWIN)
    return res


def score(code, v, out, tag):
    f = out / f"{tag}_{v}_test.html"
    f.write_text(re.sub(r"</body>", lambda m: TEST + "</body>", code, count=1, flags=re.I) if re.search(r"</body>", code, re.I) else code + TEST, encoding="utf-8")
    res = chrome_run(f, shot=str(out / f"{tag}_{v}.png"))
    low = code.lower()
    st = [("a single <script>", len(re.findall(r"<script\b", low)) == 1), ("no inline on*", not re.search(r"\son\w+\s*=", low)), ("no external resources", not re.search(r"https?://", low))]
    rows = [(n, ok) for n, ok in (res or []) if v == "v2" or "(v2)" not in n]
    return {"passed": sum(ok for _, ok in rows) + sum(ok for _, ok in st), "total": len(rows) + len(st), "runs": res is not None, "failures": [n for n, ok in rows + st if not ok]}


def main():
    label, moe = sys.argv[1], "--moe" in sys.argv
    steps = int(sys.argv[sys.argv.index("--steps") + 1]) if "--steps" in sys.argv else 6
    out = ROOT / "data" / "html" / label
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=hc.NOWIN)
    time.sleep(2)
    log = open(ROOT / "tools" / f"snake_{label}.log", "w")
    srv = subprocess.Popen([sys.executable, "-I", str(ROOT / "scripts" / "serve.py"), str(PORT)] + (["--moe"] if moe else []), stdout=log, stderr=subprocess.STDOUT, creationflags=hc.NOWIN)
    info = {"label": label, "moe": moe}
    try:
        for _ in range(900):
            try:
                with urllib.request.urlopen(f"http://localhost:{PORT}/health", timeout=3) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(1)
        say = lambda tag: (lambda s: print(f"  [{label} {tag}] {s}", flush=True))
        t0 = time.time()
        r1 = ag.agent(SPEC1, "html", steps=steps, port=PORT, log=say("v1"))
        t1 = time.time() - t0
        task2 = (SPEC1 + "\n\nYour current version of the game:\n```html\n" + r1["code"] + "\n```\n\nApply these changes to your current version and return the COMPLETE game"
                 "(the original requirements still apply):\n" + SPEC2.split("Changes:", 1)[1])
        t0 = time.time()
        r2 = ag.agent(task2, "html", steps=steps, port=PORT, log=say("v2"), spec=SPEC1 + "\n" + SPEC2)
        t2 = time.time() - t0
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(srv.pid)], capture_output=True, creationflags=hc.NOWIN)
        subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=hc.NOWIN)
    for v, r, secs in (("v1", r1, t1), ("v2", r2, t2)):
        (out / f"final_{v}.html").write_text(r["code"], encoding="utf-8")
        (out / f"first_{v}.html").write_text(r["first"], encoding="utf-8")
        info[v] = {"first_attempt": score(r["first"], v, out, "first"), "final": score(r["code"], v, out, "final"), "steps": r["steps"], "trace": r["log"], "seconds": round(secs)}
        d = info[v]
        print(f"{label} {v}: 1st attempt {d['first_attempt']['passed']}/{d['first_attempt']['total']} | final {d['final']['passed']}/{d['final']['total']} | steps {d['steps']} | {d['seconds']} s", flush=True)
        print(f"   failing 1st attempt: {d['first_attempt']['failures']}", flush=True)
        print(f"   failing final:       {d['final']['failures']}", flush=True)
    (out / "result.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
