"""Independent verifier loop on the snake game: score -> send back only the failures -> fix (max. 3 rounds).

Usage: python -I scripts/snake_loop.py <label> <source_dir> [--moe] [--v 1|2]
Starts from the final code saved by snake_eval.py in data/html/<source_dir>/final_v<N>.html.
"""
import json
import pathlib
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")
import agent as ag  # noqa: E402
import html_compare as hc  # noqa: E402
import snake_eval as se  # noqa: E402

HINTS = {
    "title": "The <title> must be exactly \"Snake\".",
    "canvas 400x400": "There must be a <canvas id=\"board\"> with attributes width=400 and height=400.",
    "window.game complete": "window.game must exist with the properties snake (array), food, direction, state, score and the function step(). They must be plain properties that the game reads and writes (not copies).",
    "initial state": "On load: snake [{x:10,y:10},{x:9,y:10},{x:8,y:10}], direction \"right\", state \"waiting\", score 0.",
    "score text": "#score must show exactly \"Score: 0\" at the start.",
    "message hidden at start": "#message must exist and be hidden (display: none) while the game has not ended.",
    "restart button": "There must be a <button id=\"restart\"> with the text \"Restart\".",
    "first arrow: playing and up": "In the \"waiting\" state, pressing ArrowUp must set direction \"up\" AND state \"playing\".",
    "step moves the head": "With state \"playing\", game.step() must move the head one cell in the current direction.",
    "no 180-degree turn": "Going up, pressing ArrowDown must be ignored (direction stays \"up\"); the same applies to the other opposite pairs.",
    "WASD (a=left, W=up)": "The a and W keys (lower or upper case) must change the direction to left and up respectively.",
    "eat: grows 1": "If game.food matches the new head, the snake grows 1 cell (the tail is not removed).",
    "eat: +10 score and text": "When eating, game.score goes up by 10 and #score shows \"Score: 10\".",
    "new food valid and free": "After eating, game.food moves to another free cell inside the board (0-19) not occupied by the snake.",
    "wall: game over": "If the head leaves the board, state becomes \"over\".",
    "Game over message visible": "When the game ends, #message becomes visible with the text \"Game over\".",
    "over: step does nothing": "With state \"over\", game.step() must not move the snake.",
    "R restarts": "The R key (r or R) must restart the game in ANY state, also when state is \"over\" (which is when it is used most). It returns to the initial state: snake of 3 cells, direction \"right\", state \"waiting\", score 0, #score \"Score: 0\" and #message hidden.",
    "eat 4 in a row": "After restarting and pressing ArrowRight, eating 4 times in a row leaves 7 cells and 40 points.",
    "hits itself": "If the head enters a cell occupied by its own body, state becomes \"over\".",
    "Restart button": "Clicking #restart restarts the game (initial state) and hides #message.",
    "Space pauses": "In the \"playing\" state, pressing Space (key \" \") sets state \"paused\".",
    "Space resumes": "In the \"paused\" state, pressing Space goes back to \"playing\".",
    "moves on its own (>=3 cells in 0.8 s)": "With state \"playing\", a setInterval of 150 ms must call step(): in 0.8 s the head advances at least 3 cells.",
    "head pixel #3ecf8e": "The center of the head cell on the canvas must be #3ecf8e (fill almost the whole cell).",
    "tail pixel #3ecf8e": "The center of the tail cell must be #3ecf8e.",
    "food pixel #ff5d5d": "The center of the food cell must be #ff5d5d.",
    "background #0f1318 (pixel or canvas CSS)": "The canvas background must be #0f1318.",
    "(v2) best score saved = 10": "When a game with 10 points ends, localStorage[\"snake-best\"] must be \"10\" (text) and #best must show \"Best: 10\".",
    "(v2) best score = 40": "When another game with 40 points (higher) ends, localStorage[\"snake-best\"] becomes \"40\" and #best shows \"Best: 40\".",
    "(v2) interval after 4 foods = 150": "game.interval is 150 at the start and stays at 150 after 4 foods.",
    "(v2) interval drops to 140 after 5 foods": "game.interval drops by 10 every 5 foods of the game (150 -> 140 at the 5th) and the timer uses the current value.",
    "(v2) interval back to 150 on restart": "On restart, game.interval goes back to 150.",
    "(v2) P pauses": "The P key goes from \"playing\" to \"paused\".",
    "(v2) P resumes": "The P key goes from \"paused\" to \"playing\".",
    "a single <script>": "There must be a single <script>.",
    "no inline on*": "No inline attributes (onclick=...).",
    "no external resources": "No http:// or https://.",
}


def feedback(failures):
    lines = [f"- {HINTS.get(n, n)}" for n in failures]
    return "\n".join(lines)


def main():
    label, src = sys.argv[1], sys.argv[2]
    moe = "--moe" in sys.argv
    v = "v" + (sys.argv[sys.argv.index("--v") + 1] if "--v" in sys.argv else "1")
    out = hc.ROOT / "data" / "html" / label
    out.mkdir(parents=True, exist_ok=True)
    spec = se.SPEC1 if v == "v1" else se.SPEC1 + "\n" + se.SPEC2
    code = (hc.ROOT / "data" / "html" / src / f"final_{v}.html").read_text(encoding="utf-8")
    subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=hc.NOWIN)
    time.sleep(2)
    log = open(hc.ROOT / "tools" / f"snakeloop_{label}.log", "w")
    srv = subprocess.Popen([sys.executable, "-I", str(hc.ROOT / "scripts" / "serve.py"), str(hc.PORT)] + (["--moe"] if moe else []), stdout=log, stderr=subprocess.STDOUT, creationflags=hc.NOWIN)
    hist = []
    try:
        for _ in range(900):
            try:
                with urllib.request.urlopen(f"http://localhost:{hc.PORT}/health", timeout=3) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(1)
        for round_ in range(0, 4):
            (out / f"round{round_}_{v}.html").write_text(code, encoding="utf-8")
            r = se.score(code, v, out, f"round{round_}")
            hist.append({"round": round_, "passed": r["passed"], "total": r["total"], "failures": r["failures"]})
            print(f"{label} {v} round {round_}: {r['passed']}/{r['total']}  failing: {r['failures']}", flush=True)
            if not r["failures"] or round_ == 3:
                break
            task = (se.SPEC1 + ("\n\n" + se.SPEC2 if v == "v2" else "") + "\n\nYour current version of the game:\n```html\n" + code + "\n```\n\nI ran behaviour tests on it and these FAIL:\n"
                    + feedback(r["failures"]) + "\n\nFix only those failures without breaking what already works and return the COMPLETE game in a single ```html block.")
            res = ag.agent(task, "html", steps=3, port=hc.PORT, log=lambda s: print(f"    [{label}] {s}", flush=True), spec=spec)
            code = res["code"]
    finally:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(srv.pid)], capture_output=True, creationflags=hc.NOWIN)
        subprocess.run(["taskkill", "/F", "/IM", "llama-server.exe"], capture_output=True, creationflags=hc.NOWIN)
    (out / f"history_{v}.json").write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
