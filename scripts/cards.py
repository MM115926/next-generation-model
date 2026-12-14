"""Per-language knowledge cards: syntax and API that a 7B tends to get wrong.

Every claim was checked against the indexed official documentation (Godot 4.7, GodotSharp, .NET).
They are injected into the agent's system prompt; they do not replace the per-error docs lookup.
"""
GDSCRIPT = """GDScript notes (Godot 4.7), checked against the official documentation:
- Conditional as an expression: `x = a if cond else b`. There is no `cond ? a : b`.
- There are no nested functions and no `def`: write helpers as another `static func` at script level. A lambda must be assigned to a variable: `var f = func(a, b): return a < b`.
- There are no slices `a[1:3]` or `a[-k:]`: use `a.slice(begin, end)` (Array) or `s.substr(from, len)` (String). The negative index `a[-1]` does work.
- There is no `//`: with two ints, `/` already does integer division. Modulo is `%`; for a non-negative result use `posmod(a, b)`.
- Array: `append`, `push_back`, `pop_back`, `insert(i, x)`, `remove_at(i)` (not `remove`), `is_empty()`, `size()`, `has(x)`, `sort()`, `sort_custom(callable)`, `reverse()`, `duplicate()`, `slice()`. Dictionary: `d.get(k, default)`, `d.has(k)`, `d.keys()`.
- String: `length()`, `to_lower()`, `to_upper()`, `s[i]` (1-character String), `unicode_at(i)` (code), `String.chr(code)` (creates the character), `str(x)`, `int(s)`, `split(sep)`, `reverse()`, `substr(from, len)`, `is_valid_int()`.
- Globals: `min`, `max`, `abs`, `clamp`, `floor`, `sin`, `cos`, `deg_to_rad`, `posmod`, `lerp` and the constant `PI`. There is no `Math` class.
- There are no tuples: `(a, b)` does not exist; group with an Array `[a, b]`. The `%` operator only works with integers: for floats use `fposmod(x, y)`.
- Consistent indentation (tabs or spaces, not mixed); `elif`, `and`/`or`/`not`, `pass`, `for x in range(n):`, `var x: int = 0`."""

CSHARP = """C# notes with GodotSharp 4.7 and .NET, checked against the official documentation:
- `Vector2` has UPPERCASE fields (`v.X`, `v.Y`) and PascalCase methods (`LimitLength`, `Normalized`, `Rotated`, `Lerp`, `MoveToward`, `Snapped`, `DistanceTo`, `Bounce`, `Reflect`). Work with `float`, not `double`.
- Utilities are in `Godot.Mathf` (`DegToRad`, `RadToDeg`, `PosMod`, `Clamp`, `Round`, `Floor`, `Sin`, `Cos`); `Mathf.Deg2Rad` does not exist.
- `Math.Round` and `Mathf.Round` round .5 to the nearest even; if you need .5 rounded up use `Mathf.Floor(x + 0.5f)`.
- Integer division truncates toward zero and `%` keeps the sign of the dividend (`Mathf.PosMod` gives a non-negative result)."""

HTML = """Notes for single-file HTML pages (everything is checked by loading the page in a browser):
- Every id, class and attribute the task mentions must exist EXACTLY as written, also on the elements you create from JavaScript (`li.className = 'x'`, `btn.dataset.filter = 'y'`).
- If the task says "when checked, the element receives the class X", add that class with `classList.toggle('X', checkbox.checked)`; the style (strikethrough, colors) goes in CSS on that class.
- If innerHTML is forbidden, create nodes with `document.createElement` and `textContent`; to empty a list use `while (list.firstChild) list.removeChild(list.firstChild)` or `replaceChildren()`.
- To hide by filter use `li.style.display = 'none'` instead of removing the elements.
- Colors: write the exact hex value from the task in the CSS (buttons, borders, checkbox with `accent-color`)."""

CARDS = {"gdscript": GDSCRIPT, "csharp": CSHARP, "html": HTML}

# compiler/runtime error -> advice. Each rule comes from a real failure and was checked against the official docs.
RULES = {
    "gdscript": [
        (r'Expected closing "\)" after grouping expression', "GDScript has no tuples: `(a, b)` does not exist. Group values with an Array `[a, b]`."),
        (r'Unexpected "\?"', "GDScript has no `cond ? a : b`. Write `a if cond else b`."),
        (r"Standalone lambdas", "GDScript does not allow named nested functions. Define the helper as another `static func` at script level, or assign the lambda to a variable: `var f = func(a): return a`."),
        (r'Expected "\]" after subscription index', "GDScript has no slices `a[i:j]`. Use `a.slice(begin, end)` (Array) or `s.substr(from, len)` (String)."),
        (r'Expected expression after "/" operator', "GDScript has no `//`: with two integers `/` already does integer division."),
        (r"Nonexistent function 'remove' in base 'Array'", "`Array.remove` no longer exists: use `remove_at(index)`."),
        (r"operator '%'", "`%` only accepts integers in GDScript. For floats use `fposmod(x, y)`; for non-negative integer results `posmod(a, b)`."),
        (r"\[timeout\]", "The script did not finish: with `extends SceneTree` the code goes in `func _init():` (not `_ready`) and it must ALWAYS end with `quit(0)` (or `quit(1)`; a failed `assert` does not kill the process)."),
        (r"Mixed use of tabs and spaces|Unindent|Expected indented block", "Invalid indentation in GDScript: use only tabs or only spaces, and a block after every `:`."),
    ],
    "csharp": [
        (r"CS0103.*'(?:x|y)'", "In GodotSharp the Vector2 fields are `X` and `Y` (uppercase)."),
        (r"CS0266|CS0029", "Implicit conversion not allowed (e.g. double to float): use `float` and the `f` suffix on literals, or an explicit cast."),
    ],
    "rust": [
        (r"E0282", "Rust cannot infer the type: annotate the variable, e.g. `let mut v: Vec<Vec<i64>> = Vec::new();`."),
        (r"E0308", "Mismatched types: check i64 versus usize (`as i64`/`as usize`) and &str versus String (`.to_string()`)."),
    ],
}


def advice(lang, out):
    """Advice from the rules that match the error text."""
    import re
    return [adv for rx, adv in RULES.get(lang, []) if re.search(rx, out or "")]


def card(lang):
    return CARDS.get(lang, "")
