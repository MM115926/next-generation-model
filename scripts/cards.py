"""Tarjetas de conocimiento por lenguaje: sintaxis y API que un 7B suele confundir.

Cada afirmación se verificó contra la documentación oficial indexada (Godot 4.7, GodotSharp, .NET).
Se inyectan en el prompt del sistema del agente; no sustituyen a la consulta de docs por error.
"""
GDSCRIPT = """Notas de GDScript (Godot 4.7), verificadas con la documentación oficial:
- Condicional como expresión: `x = a if cond else b`. No existe `cond ? a : b`.
- No hay funciones anidadas ni `def`: pon las auxiliares como otra `static func` a nivel de script. Una lambda debe asignarse a una variable: `var f = func(a, b): return a < b`.
- No hay cortes `a[1:3]` ni `a[-k:]`: usa `a.slice(begin, end)` (Array) o `s.substr(from, len)` (String). El índice negativo `a[-1]` sí vale.
- No existe `//`: con dos int, `/` ya divide como entero. Módulo `%`; para resultado no negativo usa `posmod(a, b)`.
- Array: `append`, `push_back`, `pop_back`, `insert(i, x)`, `remove_at(i)` (no `remove`), `is_empty()`, `size()`, `has(x)`, `sort()`, `sort_custom(callable)`, `reverse()`, `duplicate()`, `slice()`. Dictionary: `d.get(k, defecto)`, `d.has(k)`, `d.keys()`.
- String: `length()`, `to_lower()`, `to_upper()`, `s[i]` (String de 1 carácter), `unicode_at(i)` (código), `String.chr(codigo)` (crea el carácter), `str(x)`, `int(s)`, `split(sep)`, `reverse()`, `substr(from, len)`, `is_valid_int()`.
- Globales: `min`, `max`, `abs`, `clamp`, `floor`, `sin`, `cos`, `deg_to_rad`, `posmod`, `lerp` y la constante `PI`. No existe la clase `Math`.
- No hay tuplas: `(a, b)` no existe; agrupa con un Array `[a, b]`. El operador `%` solo vale con enteros: para floats usa `fposmod(x, y)`.
- Sangría coherente (tabuladores o espacios, sin mezclar); `elif`, `and`/`or`/`not`, `pass`, `for x in range(n):`, `var x: int = 0`."""

CSHARP = """Notas de C# con GodotSharp 4.7 y .NET, verificadas con la documentación oficial:
- `Vector2` tiene campos en MAYÚSCULA (`v.X`, `v.Y`) y métodos PascalCase (`LimitLength`, `Normalized`, `Rotated`, `Lerp`, `MoveToward`, `Snapped`, `DistanceTo`, `Bounce`, `Reflect`). Trabaja con `float`, no `double`.
- Utilidades en `Godot.Mathf` (`DegToRad`, `RadToDeg`, `PosMod`, `Clamp`, `Round`, `Floor`, `Sin`, `Cos`); no existe `Mathf.Deg2Rad`.
- `Math.Round` y `Mathf.Round` redondean .5 al par más cercano; si necesitas .5 hacia arriba usa `Mathf.Floor(x + 0.5f)`.
- La división de enteros trunca hacia cero y `%` conserva el signo del dividendo (`Mathf.PosMod` da no negativo)."""

HTML = """Notas para páginas HTML de un solo fichero (todo se comprueba cargándola en un navegador):
- Cada id, clase y atributo que cite el enunciado debe existir TAL CUAL, también en los elementos que creas desde JavaScript (`li.className = 'x'`, `btn.dataset.filtro = 'y'`).
- Si el enunciado dice "al marcar, el elemento recibe la clase X", añade esa clase con `classList.toggle('X', casilla.checked)`; el estilo (tachado, colores) va en CSS sobre esa clase.
- Si prohíbe innerHTML, crea nodos con `document.createElement` y `textContent`; para vaciar una lista usa `while (lista.firstChild) lista.removeChild(lista.firstChild)` o `replaceChildren()`.
- Para ocultar por filtro usa `li.style.display = 'none'` en vez de borrar los elementos.
- Colores: escribe el hexadecimal exacto del enunciado en el CSS (botones, bordes, casilla con `accent-color`)."""

CARDS = {"gdscript": GDSCRIPT, "csharp": CSHARP, "html": HTML}

# error del compilador/ejecución -> consejo. Cada regla viene de un fallo real y se comprobó con la doc oficial.
RULES = {
    "gdscript": [
        (r'Expected closing "\)" after grouping expression', "GDScript no tiene tuplas: `(a, b)` no existe. Agrupa valores con un Array `[a, b]`."),
        (r'Unexpected "\?"', "GDScript no tiene `cond ? a : b`. Se escribe `a if cond else b`."),
        (r"Standalone lambdas", "GDScript no admite funciones anidadas con nombre. Define la auxiliar como otra `static func` a nivel de script, o asigna la lambda a una variable: `var f = func(a): return a`."),
        (r'Expected "\]" after subscription index', "GDScript no tiene cortes `a[i:j]`. Usa `a.slice(begin, end)` (Array) o `s.substr(from, len)` (String)."),
        (r'Expected expression after "/" operator', "GDScript no tiene `//`: con dos enteros `/` ya divide como entero."),
        (r"Nonexistent function 'remove' in base 'Array'", "`Array.remove` ya no existe: usa `remove_at(index)`."),
        (r"operator '%'", "`%` solo admite enteros en GDScript. Para floats usa `fposmod(x, y)`; para enteros no negativos `posmod(a, b)`."),
        (r"\[timeout\]", "El script no terminó: en `extends SceneTree` el código va en `func _init():` (no `_ready`) y debe acabar SIEMPRE con `quit(0)` (o `quit(1)`; un `assert` fallido no mata el proceso)."),
        (r"Mixed use of tabs and spaces|Unindent|Expected indented block", "Sangría inválida en GDScript: usa solo tabuladores o solo espacios, y un bloque tras cada `:`."),
    ],
    "csharp": [
        (r"CS0103.*'(?:x|y)'", "En GodotSharp los campos de Vector2 son `X` e `Y` (mayúscula)."),
        (r"CS0266|CS0029", "Conversión implícita no permitida (p. ej. double a float): usa `float` y el sufijo `f` en los literales, o un cast explícito."),
    ],
    "rust": [
        (r"E0282", "Rust no puede inferir el tipo: anota la variable, p. ej. `let mut v: Vec<Vec<i64>> = Vec::new();`."),
        (r"E0308", "Tipos incompatibles: revisa i64 frente a usize (`as i64`/`as usize`) y &str frente a String (`.to_string()`)."),
    ],
}


def advice(lang, out):
    """Consejos de las reglas que casan con el texto del error."""
    import re
    return [adv for rx, adv in RULES.get(lang, []) if re.search(rx, out or "")]


def card(lang):
    return CARDS.get(lang, "")
