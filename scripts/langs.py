"""Tareas con tests ocultos y ejecutores para Python, JavaScript, Rust, C# y GDScript (Godot 4.7).

Cada tarea tiene una referencia en Python (`ref`) que genera los resultados esperados, así que
los casos no se escriben a mano. El arnés imprime una línea `R:<json>` por caso; se compara sin
espacios. Los lenguajes comparten tareas; las de API de Godot solo existen en gdscript y csharp.
"""
import json
import os
import math
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
GODOT = pathlib.Path(os.environ.get("NGM_GODOT") or shutil.which("godot") or "godot")  # consola de Godot 4.7 (.NET); NGM_GODOT para fijar la ruta
CS_DIR = ROOT / "tools" / "cs_run"
LANGS = ("python", "javascript", "rust", "csharp", "gdscript")
FENCE = {"python": "python", "javascript": "javascript", "rust": "rust", "csharp": "csharp", "gdscript": "gdscript"}


# ---------------- referencias en Python ----------------
def _fizz(n):
    return ["FizzBuzz" if i % 15 == 0 else "Fizz" if i % 3 == 0 else "Buzz" if i % 5 == 0 else str(i) for i in range(1, n + 1)]


def _pal(s):
    t = [c.lower() for c in s if c.isalnum()]
    return t == t[::-1]


def _two(nums, target):
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] + nums[j] == target:
                return [i, j]
    return []


def _top(text, n):
    cnt = {}
    for w in re.findall(r"[a-z]+", text.lower()):
        cnt[w] = cnt.get(w, 0) + 1
    return [w for w, _ in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))][:n]


def _merge(iv):
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _roman(s):
    v = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    t = 0
    for i, c in enumerate(s):
        t += -v[c] if i + 1 < len(s) and v[c] < v[s[i + 1]] else v[c]
    return t


def _bal(s):
    st, pair = [], {")": "(", "]": "[", "}": "{"}
    for c in s:
        if c in "([{":
            st.append(c)
        elif c in pair:
            if not st or st.pop() != pair[c]:
                return False
    return not st


def _gcd(nums):
    g = 0
    for x in nums:
        g = math.gcd(g, x)
    return g


def _limit(v, m):
    d = math.hypot(*v)
    return list(v) if d <= m or d == 0 else [v[0] / d * m, v[1] / d * m]


def _rot(p, c, deg):
    a, x, y = math.radians(deg), p[0] - c[0], p[1] - c[1]
    return [x * math.cos(a) - y * math.sin(a) + c[0], x * math.sin(a) + y * math.cos(a) + c[1]]


def _toward(cur, tgt, step):
    dx, dy = tgt[0] - cur[0], tgt[1] - cur[1]
    d = math.hypot(dx, dy)
    return list(tgt) if d <= step or d == 0 else [cur[0] + dx / d * step, cur[1] + dy / d * step]


def _wrap(i, n):
    return ((i % n) + n) % n


def _snap(v, cell):
    return [math.floor(v[0] / cell + 0.5) * cell, math.floor(v[1] / cell + 0.5) * cell]


T = lambda **k: k
TASKS = [
    T(id="fizzbuzz", desc="Devuelve la lista de textos de 1 a n: 'Fizz' si es múltiplo de 3, 'Buzz' si lo es de 5, 'FizzBuzz' si lo es de ambos, y si no el número como texto. n=0 da lista vacía.",
      ref=_fizz, types=["int"], ret="json", vis=[[3], [5]], hid=[[1], [15], [0], [20]],
      sig=dict(python="def fizzbuzz(n: int) -> list[str]:", javascript="function fizzbuzz(n)", rust="fn fizzbuzz(n: i64) -> Vec<String>",
               csharp="public static List<string> FizzBuzz(int n)", gdscript="static func fizzbuzz(n: int) -> Array:"), cs="FizzBuzz"),
    T(id="is_palindrome", desc="Dice si el texto es un palíndromo ignorando mayúsculas y todo carácter que no sea letra o dígito. El texto vacío es palíndromo.",
      ref=_pal, types=["str"], ret="json", vis=[["Anita lava la tina"], ["hola"]], hid=[["A man, a plan, a canal: Panama"], [""], ["No lemon, no melon"], ["ab"], ["12321"], ["race a car"]],
      sig=dict(python="def is_palindrome(s: str) -> bool:", javascript="function is_palindrome(s)", rust="fn is_palindrome(s: &str) -> bool",
               csharp="public static bool IsPalindrome(string s)", gdscript="static func is_palindrome(s: String) -> bool:"), cs="IsPalindrome"),
    T(id="two_sum", desc="Dada una lista de enteros y un objetivo, devuelve [i, j] con i<j, la primera pareja (por i y luego por j) cuyos valores sumen el objetivo; lista vacía si no hay.",
      ref=_two, types=["list[int]", "int"], ret="json", vis=[[[2, 7, 11, 15], 9], [[1, 2, 3], 10]], hid=[[[3, 2, 4], 6], [[3, 3], 6], [[], 0], [[-1, -2, -3, -4, -5], -8], [[0, 4, 3, 0], 0], [[5, 75, 25], 100]],
      sig=dict(python="def two_sum(nums: list[int], target: int) -> list[int]:", javascript="function two_sum(nums, target)", rust="fn two_sum(nums: Vec<i64>, target: i64) -> Vec<i64>",
               csharp="public static int[] TwoSum(int[] nums, int target)", gdscript="static func two_sum(nums: Array, target: int) -> Array:"), cs="TwoSum"),
    T(id="top_words", desc="Devuelve las n palabras más frecuentes del texto. Una palabra es una secuencia de letras a-z (sin distinguir mayúsculas; cualquier otro carácter separa palabras). Orden: más frecuente primero y, en empate, alfabético.",
      ref=_top, types=["str", "int"], ret="json", vis=[["a b a c b a", 2], ["Hola hola, mundo!", 1]], hid=[["x y z", 5], ["the cat the dog the end cat", 2], ["", 3], ["b b a a c", 3], ["It's it's IT", 2]],
      sig=dict(python="def top_words(text: str, n: int) -> list[str]:", javascript="function top_words(text, n)", rust="fn top_words(text: &str, n: i64) -> Vec<String>",
               csharp="public static List<string> TopWords(string text, int n)", gdscript="static func top_words(text: String, n: int) -> Array:"), cs="TopWords"),
    T(id="merge_intervals", desc="Une intervalos [a,b] que se solapan o se tocan (a <= fin del anterior) y devuelve la lista ordenada por inicio. La lista de entrada puede venir desordenada.",
      ref=_merge, types=["list[list[int]]"], ret="json", vis=[[[[1, 3], [2, 6], [8, 10]]], [[[1, 4], [4, 5]]]], hid=[[[]], [[[5, 7], [1, 2], [2, 4]]], [[[1, 10], [2, 3]]], [[[1, 2], [4, 5]]], [[[3, 4], [1, 2], [2, 3], [10, 12], [11, 15]]]],
      sig=dict(python="def merge_intervals(iv: list[list[int]]) -> list[list[int]]:", javascript="function merge_intervals(iv)", rust="fn merge_intervals(iv: Vec<Vec<i64>>) -> Vec<Vec<i64>>",
               csharp="public static int[][] MergeIntervals(int[][] iv)", gdscript="static func merge_intervals(iv: Array) -> Array:"), cs="MergeIntervals"),
    T(id="roman_to_int", desc="Convierte un número romano válido (I V X L C D M, con restas como IV o CM) a entero.",
      ref=_roman, types=["str"], ret="json", vis=[["III"], ["IV"]], hid=[["LVIII"], ["MCMXCIV"], ["IX"], ["XLII"], ["MMXXIV"], ["CDXLIV"]],
      sig=dict(python="def roman_to_int(s: str) -> int:", javascript="function roman_to_int(s)", rust="fn roman_to_int(s: &str) -> i64",
               csharp="public static int RomanToInt(string s)", gdscript="static func roman_to_int(s: String) -> int:"), cs="RomanToInt"),
    T(id="balanced", desc="Dice si los paréntesis (), corchetes [] y llaves {} del texto están balanceados y bien anidados. Cualquier otro carácter se ignora. Texto vacío es balanceado.",
      ref=_bal, types=["str"], ret="json", vis=[["([]){}"], ["(]"]], hid=[[""], ["((("], ["a(b[c]{d}e)f"], ["{[}]"], [")("], ["[({})]"], ["(()"]],
      sig=dict(python="def balanced(s: str) -> bool:", javascript="function balanced(s)", rust="fn balanced(s: &str) -> bool",
               csharp="public static bool Balanced(string s)", gdscript="static func balanced(s: String) -> bool:"), cs="Balanced"),
    T(id="gcd_list", desc="Devuelve el máximo común divisor de todos los enteros no negativos de la lista. Lista vacía devuelve 0; el MCD de [0, x] es x.",
      ref=_gcd, types=["list[int]"], ret="json", vis=[[[12, 18]], [[7]]], hid=[[[]], [[0, 5]], [[24, 36, 60]], [[17, 31]], [[100, 75, 50, 25]], [[0, 0]]],
      sig=dict(python="def gcd_list(nums: list[int]) -> int:", javascript="function gcd_list(nums)", rust="fn gcd_list(nums: Vec<i64>) -> i64",
               csharp="public static int GcdList(int[] nums)", gdscript="static func gcd_list(nums: Array) -> int:"), cs="GcdList"),
    # --- API de Godot (solo gdscript y csharp) ---
    T(id="limit_vec", langs=("gdscript", "csharp"), desc="Devuelve el vector `v` con su longitud limitada a `max_len`: si ya es más corto se devuelve igual, si no se escala a longitud `max_len` conservando la dirección.",
      ref=_limit, types=["v2", "float"], ret="v2", vis=[[[3, 4], 2.0], [[1, 1], 5.0]], hid=[[[0, 0], 1.0], [[-6, 8], 5.0], [[0.5, 0], 0.25], [[3, -4], 10.0]],
      sig=dict(gdscript="static func limit_vec(v: Vector2, max_len: float) -> Vector2:", csharp="public static Vector2 LimitVec(Vector2 v, float maxLen)"), cs="LimitVec"),
    T(id="rotate_around", langs=("gdscript", "csharp"), desc="Rota el punto `p` alrededor del punto `c` un ángulo en GRADOS (sentido positivo de Godot: x' = x·cos − y·sin, y' = x·sin + y·cos sobre el vector p−c) y devuelve el punto resultante.",
      ref=_rot, types=["v2", "v2", "float"], ret="v2", vis=[[[1, 0], [0, 0], 90.0], [[2, 1], [1, 1], 180.0]], hid=[[[3, 4], [1, 2], 45.0], [[0, 0], [0, 0], 30.0], [[5, 5], [2, 2], -90.0], [[1, 1], [0, 0], 360.0]],
      sig=dict(gdscript="static func rotate_around(p: Vector2, c: Vector2, deg: float) -> Vector2:", csharp="public static Vector2 RotateAround(Vector2 p, Vector2 c, float deg)"), cs="RotateAround"),
    T(id="move_toward_vec", langs=("gdscript", "csharp"), desc="Mueve `cur` hacia `target` como máximo `step` unidades sin pasarse: si la distancia es <= step devuelve `target`.",
      ref=_toward, types=["v2", "v2", "float"], ret="v2", vis=[[[0, 0], [10, 0], 3.0], [[0, 0], [1, 1], 5.0]], hid=[[[0, 0], [3, 4], 2.5], [[5, 5], [5, 5], 1.0], [[-2, 1], [4, -7], 4.0], [[1, 1], [1, 3], 2.0]],
      sig=dict(gdscript="static func move_toward_vec(cur: Vector2, target: Vector2, step: float) -> Vector2:", csharp="public static Vector2 MoveTowardVec(Vector2 cur, Vector2 target, float step)"), cs="MoveTowardVec"),
    T(id="wrap_index", langs=("gdscript", "csharp"), desc="Devuelve `i` envuelto al rango [0, n) de forma circular, también para índices negativos (módulo siempre no negativo). n > 0.",
      ref=_wrap, types=["int", "int"], ret="json", vis=[[5, 3], [-1, 4]], hid=[[0, 5], [-7, 3], [12, 12], [-12, 12], [100, 7], [-1, 1]],
      sig=dict(gdscript="static func wrap_index(i: int, n: int) -> int:", csharp="public static int WrapIndex(int i, int n)"), cs="WrapIndex"),
    T(id="snap_to_grid", langs=("gdscript", "csharp"), desc="Redondea cada componente de `v` al múltiplo más cercano de `cell` (cell > 0) y devuelve el vector.",
      ref=_snap, types=["v2", "float"], ret="v2", vis=[[[13, 27], 10.0], [[4, 6], 8.0]], hid=[[[0, 0], 16.0], [[-13, -27], 10.0], [[7.4, 7.6], 2.0], [[100, 1], 32.0]],
      sig=dict(gdscript="static func snap_to_grid(v: Vector2, cell: float) -> Vector2:", csharp="public static Vector2 SnapToGrid(Vector2 v, float cell)"), cs="SnapToGrid"),
]

# ---------------- conjunto de validación (hold-out): no se usa para ajustar nada ----------------
def _vowels(s):
    return sum(c in "aeiou" for c in s.lower())


def _maxsub(nums):
    if not nums:
        return 0
    best = cur = nums[0]
    for x in nums[1:]:
        cur = max(x, cur + x)
        best = max(best, cur)
    return best


def _rot_list(nums, k):
    if not nums:
        return []
    k %= len(nums)
    return nums[-k:] + nums[:-k] if k else list(nums)


def _anagram(a, b):
    f = lambda s: sorted(c.lower() for c in s if c != " ")
    return f(a) == f(b)


def _prefix(a, b):
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return a[:i]


def _second(nums):
    u = sorted(set(nums))
    return u[-2] if len(u) >= 2 else -1


def _caesar(s, shift):
    out = []
    for c in s:
        if c.isascii() and c.isalpha():
            base = ord("A") if c.isupper() else ord("a")
            out.append(chr((ord(c) - base + shift) % 26 + base))
        else:
            out.append(c)
    return "".join(out)


def _pascal(n):
    row = [1]
    for _ in range(n):
        row = [1] + [row[i] + row[i + 1] for i in range(len(row) - 1)] + [1]
    return row


def _bounce(v, n):
    d = v[0] * n[0] + v[1] * n[1]
    return [v[0] - 2 * d * n[0], v[1] - 2 * d * n[1]]


def _dir_to(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = math.hypot(dx, dy)
    return [0.0, 0.0] if d == 0 else [dx / d, dy / d]


def _lerp(a, b, t):
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]


def _clampv(v, lo, hi):
    return [max(lo[0], min(hi[0], v[0])), max(lo[1], min(hi[1], v[1]))]


def _signv(v):
    return [float((x > 0) - (x < 0)) for x in v]


def _S(py, js, rs, cs, gd):
    return dict(python=py, javascript=js, rust=rs, csharp=cs, gdscript=gd)


TASKS += [
    T(id="count_vowels", set="holdout", desc="Cuenta las vocales a, e, i, o, u (sin distinguir mayúsculas) del texto. Las vocales con tilde no cuentan.", ref=_vowels, types=["str"], ret="json",
      vis=[["Hola Mundo"], ["xyz"]], hid=[[""], ["AEIOU"], ["Programming Language"], ["rhythm"], ["Queue"]],
      sig=_S("def count_vowels(s: str) -> int:", "function count_vowels(s)", "fn count_vowels(s: &str) -> i64", "public static int CountVowels(string s)", "static func count_vowels(s: String) -> int:"), cs="CountVowels"),
    T(id="max_subarray", set="holdout", desc="Devuelve la mayor suma de un subarreglo contiguo NO vacío de la lista. Lista vacía devuelve 0.", ref=_maxsub, types=["list[int]"], ret="json",
      vis=[[[1, -2, 3, 4, -1]], [[-3, -1, -2]]], hid=[[[]], [[5]], [[-2, 1, -3, 4, -1, 2, 1, -5, 4]], [[1, 2, 3]], [[0, 0]], [[-1, -1, 5, -1]]],
      sig=_S("def max_subarray(nums: list[int]) -> int:", "function max_subarray(nums)", "fn max_subarray(nums: Vec<i64>) -> i64", "public static int MaxSubarray(int[] nums)", "static func max_subarray(nums: Array) -> int:"), cs="MaxSubarray"),
    T(id="rotate_list", set="holdout", desc="Rota la lista k posiciones hacia la derecha (el último elemento pasa al principio). k puede ser mayor que la longitud o negativo (entonces rota a la izquierda). Lista vacía devuelve lista vacía.", ref=_rot_list, types=["list[int]", "int"], ret="json",
      vis=[[[1, 2, 3, 4, 5], 2], [[1, 2], 0]], hid=[[[], 3], [[1, 2, 3], 4], [[1, 2, 3, 4], -1], [[7], 5], [[1, 2, 3], 3], [[1, 2, 3, 4, 5], -7]],
      sig=_S("def rotate_list(nums: list[int], k: int) -> list[int]:", "function rotate_list(nums, k)", "fn rotate_list(nums: Vec<i64>, k: i64) -> Vec<i64>", "public static int[] RotateList(int[] nums, int k)", "static func rotate_list(nums: Array, k: int) -> Array:"), cs="RotateList"),
    T(id="dedupe_sorted", set="holdout", desc="Devuelve los valores distintos de la lista ordenados de menor a mayor.", ref=lambda n: sorted(set(n)), types=["list[int]"], ret="json",
      vis=[[[3, 1, 3, 2]], [[5, 5]]], hid=[[[]], [[1]], [[-1, -1, 0, 0, 2]], [[9, 8, 7, 8, 9]], [[0]]],
      sig=_S("def dedupe_sorted(nums: list[int]) -> list[int]:", "function dedupe_sorted(nums)", "fn dedupe_sorted(nums: Vec<i64>) -> Vec<i64>", "public static int[] DedupeSorted(int[] nums)", "static func dedupe_sorted(nums: Array) -> Array:"), cs="DedupeSorted"),
    T(id="is_anagram", set="holdout", desc="Dice si dos textos son anagramas ignorando mayúsculas y espacios (mismas letras con la misma frecuencia).", ref=_anagram, types=["str", "str"], ret="json",
      vis=[["Listen", "Silent"], ["abc", "abd"]], hid=[["", ""], ["Dormitory", "dirty room"], ["a", "aa"], ["School master", "The classroom"], ["Hello", "World"]],
      sig=_S("def is_anagram(a: str, b: str) -> bool:", "function is_anagram(a, b)", "fn is_anagram(a: &str, b: &str) -> bool", "public static bool IsAnagram(string a, string b)", "static func is_anagram(a: String, b: String) -> bool:"), cs="IsAnagram"),
    T(id="common_prefix", set="holdout", desc="Devuelve el prefijo común más largo de los dos textos (distingue mayúsculas). Si no hay, texto vacío.", ref=_prefix, types=["str", "str"], ret="json",
      vis=[["flower", "flow"], ["dog", "cat"]], hid=[["", "abc"], ["same", "same"], ["interview", "internet"], ["a", "ab"], ["Abc", "abc"]],
      sig=_S("def common_prefix(a: str, b: str) -> str:", "function common_prefix(a, b)", "fn common_prefix(a: &str, b: &str) -> String", "public static string CommonPrefix(string a, string b)", "static func common_prefix(a: String, b: String) -> String:"), cs="CommonPrefix"),
    T(id="to_binary", set="holdout", desc="Devuelve la representación binaria del entero n >= 0 como texto, sin prefijo ni ceros a la izquierda. 0 devuelve \"0\".", ref=lambda n: bin(n)[2:], types=["int"], ret="json",
      vis=[[5], [0]], hid=[[1], [8], [255], [1024], [6], [37]],
      sig=_S("def to_binary(n: int) -> str:", "function to_binary(n)", "fn to_binary(n: i64) -> String", "public static string ToBinary(int n)", "static func to_binary(n: int) -> String:"), cs="ToBinary"),
    T(id="second_largest", set="holdout", desc="Devuelve el segundo valor MAYOR DISTINTO de la lista; -1 si hay menos de dos valores distintos.", ref=_second, types=["list[int]"], ret="json",
      vis=[[[1, 3, 2]], [[4, 4]]], hid=[[[]], [[7]], [[5, 5, 4]], [[-1, -5, -3]], [[2, 2, 3, 3]], [[10, 9, 8, 10]]],
      sig=_S("def second_largest(nums: list[int]) -> int:", "function second_largest(nums)", "fn second_largest(nums: Vec<i64>) -> i64", "public static int SecondLargest(int[] nums)", "static func second_largest(nums: Array) -> int:"), cs="SecondLargest"),
    T(id="caesar", set="holdout", desc="Cifrado César: desplaza cada letra ASCII (a-z, A-Z) `shift` posiciones en el alfabeto con vuelta, conservando mayúsculas/minúsculas. Lo demás no cambia. shift puede ser negativo o mayor que 26.", ref=_caesar, types=["str", "int"], ret="json",
      vis=[["abc", 1], ["Zz", 1]], hid=[["Hello, World!", 3], ["xyz", 3], ["abc", -1], ["abc", 27], ["", 5], ["Attack at dawn", -30]],
      sig=_S("def caesar(s: str, shift: int) -> str:", "function caesar(s, shift)", "fn caesar(s: &str, shift: i64) -> String", "public static string Caesar(string s, int shift)", "static func caesar(s: String, shift: int) -> String:"), cs="Caesar"),
    T(id="pascal_row", set="holdout", desc="Devuelve la fila n (empezando en n=0 que es [1]) del triángulo de Pascal.", ref=_pascal, types=["int"], ret="json",
      vis=[[0], [3]], hid=[[1], [2], [5], [8], [10]],
      sig=_S("def pascal_row(n: int) -> list[int]:", "function pascal_row(n)", "fn pascal_row(n: i64) -> Vec<i64>", "public static int[] PascalRow(int n)", "static func pascal_row(n: int) -> Array:"), cs="PascalRow"),
    T(id="bounce", set="holdout", langs=("gdscript", "csharp"), desc="Rebota el vector `v` contra una superficie de normal UNITARIA `normal` y devuelve el vector reflejado resultante (la componente contra la normal se invierte).", ref=_bounce, types=["v2", "v2"], ret="v2",
      vis=[[[1, -1], [0, 1]], [[3, 0], [-1, 0]]], hid=[[[2, 5], [0, -1]], [[1, 1], [0.6, 0.8]], [[0, 0], [1, 0]], [[-4, 2], [1, 0]]],
      sig=dict(gdscript="static func bounce(v: Vector2, normal: Vector2) -> Vector2:", csharp="public static Vector2 Bounce(Vector2 v, Vector2 normal)"), cs="Bounce"),
    T(id="direction_to", set="holdout", langs=("gdscript", "csharp"), desc="Devuelve el vector unitario que apunta desde `a` hacia `b`. Si a y b son el mismo punto devuelve (0, 0).", ref=_dir_to, types=["v2", "v2"], ret="v2",
      vis=[[[0, 0], [3, 4]], [[1, 1], [1, 1]]], hid=[[[2, 3], [2, 10]], [[-1, -1], [4, 11]], [[5, 0], [0, 0]], [[0, 0], [0, -7]]],
      sig=dict(gdscript="static func direction_to(a: Vector2, b: Vector2) -> Vector2:", csharp="public static Vector2 DirectionTo(Vector2 a, Vector2 b)"), cs="DirectionTo"),
    T(id="lerp_vec", set="holdout", langs=("gdscript", "csharp"), desc="Interpolación lineal entre los vectores `a` y `b` con peso `t` (t=0 da a, t=1 da b; t puede salirse de [0,1]).", ref=_lerp, types=["v2", "v2", "float"], ret="v2",
      vis=[[[0, 0], [10, 20], 0.5], [[1, 1], [3, 5], 0.0]], hid=[[[0, 0], [10, 10], 1.0], [[2, -2], [-2, 2], 0.25], [[1, 2], [3, 4], 1.5], [[5, 5], [5, 5], 0.7]],
      sig=dict(gdscript="static func lerp_vec(a: Vector2, b: Vector2, t: float) -> Vector2:", csharp="public static Vector2 LerpVec(Vector2 a, Vector2 b, float t)"), cs="LerpVec"),
    T(id="clamp_vec", set="holdout", langs=("gdscript", "csharp"), desc="Limita cada componente de `v` al rango [lo, hi] componente a componente (lo.x <= hi.x y lo.y <= hi.y).", ref=_clampv, types=["v2", "v2", "v2"], ret="v2",
      vis=[[[5, -5], [0, 0], [3, 3]], [[1, 1], [0, 0], [2, 2]]], hid=[[[-1, 10], [0, 0], [4, 4]], [[2.5, 2.5], [1, 1], [2, 3]], [[0, 0], [-1, -1], [1, 1]], [[9, 9], [9, 9], [9, 9]]],
      sig=dict(gdscript="static func clamp_vec(v: Vector2, lo: Vector2, hi: Vector2) -> Vector2:", csharp="public static Vector2 ClampVec(Vector2 v, Vector2 lo, Vector2 hi)"), cs="ClampVec"),
    T(id="sign_vec", set="holdout", langs=("gdscript", "csharp"), desc="Devuelve un vector con el signo de cada componente de `v`: -1, 0 o 1.", ref=_signv, types=["v2"], ret="v2",
      vis=[[[3, -4]], [[0, 0]]], hid=[[[-0.5, 2.5]], [[7, 0]], [[0, -9]], [[-1, -1]]],
      sig=dict(gdscript="static func sign_vec(v: Vector2) -> Vector2:", csharp="public static Vector2 SignVec(Vector2 v)"), cs="SignVec"),
]

# ---------------- holdout2: creado ANTES de añadir las tarjetas de sintaxis ----------------
def _chunk(nums, size):
    return [nums[i : i + size] for i in range(0, len(nums), size)]


def _dsum(n):
    return sum(int(c) for c in str(n))


def _prime(n):
    return n >= 2 and all(n % i for i in range(2, int(n**0.5) + 1))


def _revw(s):
    return " ".join(reversed(s.split()))


def _fib(n):
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def _middle(nums):
    return sorted(nums)[len(nums) // 2] if nums else 0


def _title(s):
    return " ".join(w[:1].upper() + w[1:].lower() for w in s.split(" "))


def _perp(v):
    return [v[1], -v[0]]


def _reflect(v, n):
    d = v[0] * n[0] + v[1] * n[1]
    return [2 * n[0] * d - v[0], 2 * n[1] * d - v[1]]


def _scale_len(v, ln):
    d = math.hypot(*v)
    return [0.0, 0.0] if d == 0 else [v[0] / d * ln, v[1] / d * ln]


TASKS += [
    T(id="chunk_list", set="holdout2", desc="Parte la lista en trozos consecutivos de tamaño `size` (el último puede ser más corto). size >= 1. Lista vacía devuelve lista vacía.", ref=_chunk, types=["list[int]", "int"], ret="json",
      vis=[[[1, 2, 3, 4, 5], 2], [[1, 2], 5]], hid=[[[], 3], [[1, 2, 3, 4], 2], [[1, 2, 3], 1], [[1, 2, 3, 4, 5, 6, 7], 3], [[9], 1]],
      sig=_S("def chunk_list(nums: list[int], size: int) -> list[list[int]]:", "function chunk_list(nums, size)", "fn chunk_list(nums: Vec<i64>, size: i64) -> Vec<Vec<i64>>", "public static int[][] ChunkList(int[] nums, int size)", "static func chunk_list(nums: Array, size: int) -> Array:"), cs="ChunkList"),
    T(id="digit_sum", set="holdout2", desc="Suma de las cifras decimales del entero n >= 0.", ref=_dsum, types=["int"], ret="json",
      vis=[[123], [0]], hid=[[9], [10], [999], [1000000], [4096], [58]],
      sig=_S("def digit_sum(n: int) -> int:", "function digit_sum(n)", "fn digit_sum(n: i64) -> i64", "public static int DigitSum(int n)", "static func digit_sum(n: int) -> int:"), cs="DigitSum"),
    T(id="is_prime", set="holdout2", desc="Dice si el entero n es primo. Los menores que 2 no son primos.", ref=_prime, types=["int"], ret="json",
      vis=[[7], [8]], hid=[[0], [1], [2], [3], [4], [97], [100], [7919], [-5]],
      sig=_S("def is_prime(n: int) -> bool:", "function is_prime(n)", "fn is_prime(n: i64) -> bool", "public static bool IsPrime(int n)", "static func is_prime(n: int) -> bool:"), cs="IsPrime"),
    T(id="reverse_words", set="holdout2", desc="Invierte el orden de las palabras del texto (palabras separadas por uno o más espacios) y las une con un único espacio. Sin palabras devuelve texto vacío.", ref=_revw, types=["str"], ret="json",
      vis=[["hola mundo cruel"], ["uno"]], hid=[[""], ["  a   b  "], ["the sky is blue"], ["x y"], ["   "]],
      sig=_S("def reverse_words(s: str) -> str:", "function reverse_words(s)", "fn reverse_words(s: &str) -> String", "public static string ReverseWords(string s)", "static func reverse_words(s: String) -> String:"), cs="ReverseWords"),
    T(id="count_char", set="holdout2", desc="Cuenta cuántas veces aparece el carácter `c` (texto de longitud 1) en `s`, distinguiendo mayúsculas.", ref=lambda s, c: s.count(c), types=["str", "str"], ret="json",
      vis=[["banana", "a"], ["hola", "z"]], hid=[["", "a"], ["aAaA", "a"], ["mississippi", "s"], ["xxxx", "x"], ["a b c", " "]],
      sig=_S("def count_char(s: str, c: str) -> int:", "function count_char(s, c)", "fn count_char(s: &str, c: &str) -> i64", "public static int CountChar(string s, string c)", "static func count_char(s: String, c: String) -> int:"), cs="CountChar"),
    T(id="fib", set="holdout2", desc="n-ésimo número de Fibonacci con fib(0)=0 y fib(1)=1. 0 <= n <= 40.", ref=_fib, types=["int"], ret="json",
      vis=[[0], [10]], hid=[[1], [2], [5], [20], [30], [40]],
      sig=_S("def fib(n: int) -> int:", "function fib(n)", "fn fib(n: i64) -> i64", "public static int Fib(int n)", "static func fib(n: int) -> int:"), cs="Fib"),
    T(id="middle", set="holdout2", desc="Ordena la lista de menor a mayor y devuelve el elemento en la posición len/2 (división entera). Lista vacía devuelve 0.", ref=_middle, types=["list[int]"], ret="json",
      vis=[[[3, 1, 2]], [[5, 5, 1, 1]]], hid=[[[]], [[7]], [[4, 1]], [[9, 3, 6, 1, 8]], [[-2, -9, 0, 4]], [[2, 2, 2]]],
      sig=_S("def middle(nums: list[int]) -> int:", "function middle(nums)", "fn middle(nums: Vec<i64>) -> i64", "public static int Middle(int[] nums)", "static func middle(nums: Array) -> int:"), cs="Middle"),
    T(id="title_case", set="holdout2", desc="Pone en mayúscula la primera letra de cada palabra (separadas por un espacio) y en minúscula el resto. Conserva los espacios tal cual.", ref=_title, types=["str"], ret="json",
      vis=[["hello world"], ["PYTHON"]], hid=[[""], ["a"], ["tHE quick bROWN fox"], ["two  spaces"], ["ya Esta"]],
      sig=_S("def title_case(s: str) -> str:", "function title_case(s)", "fn title_case(s: &str) -> String", "public static string TitleCase(string s)", "static func title_case(s: String) -> String:"), cs="TitleCase"),
    T(id="perp_vec", set="holdout2", langs=("gdscript", "csharp"), desc="Devuelve el vector perpendicular a `v` con x'=v.y e y'=-v.x.", ref=_perp, types=["v2"], ret="v2",
      vis=[[[1, 0]], [[0, 2]]], hid=[[[3, 4]], [[-1, 5]], [[0, 0]], [[2.5, -1.5]]],
      sig=dict(gdscript="static func perp_vec(v: Vector2) -> Vector2:", csharp="public static Vector2 PerpVec(Vector2 v)"), cs="PerpVec"),
    T(id="reflect_vec", set="holdout2", langs=("gdscript", "csharp"), desc="Refleja `v` a través de un plano de normal UNITARIA `n`: resultado = 2·n·(v·n) − v.", ref=_reflect, types=["v2", "v2"], ret="v2",
      vis=[[[1, 1], [0, 1]], [[2, 0], [1, 0]]], hid=[[[3, -2], [0, 1]], [[1, 2], [0.6, 0.8]], [[0, 0], [1, 0]], [[-4, 1], [0, -1]]],
      sig=dict(gdscript="static func reflect_vec(v: Vector2, n: Vector2) -> Vector2:", csharp="public static Vector2 ReflectVec(Vector2 v, Vector2 n)"), cs="ReflectVec"),
    T(id="scale_to_length", set="holdout2", langs=("gdscript", "csharp"), desc="Devuelve `v` reescalado para tener longitud `len`, conservando la dirección. Si v es el vector cero devuelve (0, 0).", ref=_scale_len, types=["v2", "float"], ret="v2",
      vis=[[[3, 4], 10.0], [[0, 0], 5.0]], hid=[[[0, 2], 1.0], [[-3, 4], 2.5], [[1, 1], 0.0], [[6, 8], 5.0]],
      sig=dict(gdscript="static func scale_to_length(v: Vector2, len: float) -> Vector2:", csharp="public static Vector2 ScaleToLength(Vector2 v, float len)"), cs="ScaleToLength"),
]

for _t in TASKS:
    _t.setdefault("langs", LANGS)
    _t.setdefault("set", "dev")


def tasks_for(lang, which="all"):
    return [t for t in TASKS if lang in t["langs"] and which in ("all", t["set"])]


# ---------------- literales y arnés ----------------
def lit(lang, v, typ):
    if typ == "int":
        return str(v)
    if typ == "float":
        return f"{float(v)!r}f" if lang == "csharp" else repr(float(v))
    if typ == "str":
        return json.dumps(v)
    if typ == "v2":
        a, b = (lit(lang, float(x), "float") for x in v)
        return f"new Vector2({a}, {b})" if lang == "csharp" else f"Vector2({a}, {b})"
    inner = typ[5:-1]
    items = ", ".join(lit(lang, x, inner) for x in v)
    if lang == "rust":
        return f"vec![{items}]"
    if lang == "csharp":
        return f"new {_cs_type(typ)}{{{items}}}"
    return f"[{items}]"


def _cs_type(typ):
    return {"int": "int", "str": "string"}.get(typ) or _cs_type(typ[5:-1]) + "[]"


def expected(task, args):
    r = task["ref"](*args)
    if task["ret"] == "v2":
        return "R:" + ",".join(f"{x + 0.0:.3f}".replace("-0.000", "0.000") for x in r)
    return "R:" + json.dumps(r, separators=(",", ":"))


def build(lang, task, code, cases):
    """Devuelve {fichero: contenido} con la solución del modelo y el arnés."""
    name = task["id"]
    calls = [[lit(lang, a, t) for a, t in zip(args, task["types"])] for args in cases]
    v2 = task["ret"] == "v2"
    if lang == "python":
        h = "\nimport json as _j\ndef _r(f,*a):\n    try: print('R:'+_j.dumps(f(*a),separators=(',',':')))\n    except Exception as e: print('R:ERROR '+type(e).__name__)\n"
        return {"main.py": code + "\n" + h + "".join(f"_r({name},{','.join(c)})\n" for c in calls)}
    if lang == "javascript":
        h = "\nconst _r=(f,...a)=>{try{console.log('R:'+JSON.stringify(f(...a)))}catch(e){console.log('R:ERROR '+e.name)}};\n"
        return {"main.js": code + "\n" + h + "".join(f"_r({name},{','.join(c)});\n" for c in calls)}
    if lang == "rust":
        code = re.sub(r"\bfn\s+main\s*\(", "#[allow(dead_code)] fn _model_main(", code)
        h = ("\nfn main(){\n macro_rules! r { ($e:expr) => { match std::panic::catch_unwind(|| $e) { Ok(v) => println!(\"R:{:?}\", v), Err(_) => println!(\"R:ERROR\") } } }\n"
             + "".join(f" r!({name}({', '.join(c)}));\n" for c in calls) + "}\n")
        return {"main.rs": "#![allow(warnings)]\n" + code + "\n" + h}
    if lang == "csharp":
        usings = re.findall(r"^\s*using\s+[\w.]+;\s*$", code, re.M)
        body = re.sub(r"^\s*using\s+[\w.]+;\s*$", "", code, flags=re.M)
        if "class Solution" not in body:
            body = "public static class Solution {\n" + body + "\n}"
        show = ('Console.WriteLine($"R:{v.X:F3},{v.Y:F3}".Replace("-0.000", "0.000"));' if v2 else 'Console.WriteLine("R:" + JsonSerializer.Serialize(v));')
        head = ("using System.Text.Json;\nusing Godot;\n" + "\n".join(usings) + "\n"
                f"static void R(Func<{'Vector2' if v2 else 'object'}> f){{ try {{ var v = f(); {show} }} catch (Exception e) {{ Console.WriteLine(\"R:ERROR \" + e.GetType().Name); }} }}\n"
                + "".join(f"R(() => Solution.{task['cs']}({', '.join(c)}));\n" for c in calls))
        return {"Program.cs": head + "\n" + body}
    if lang == "gdscript":
        fmt = 'print("R:%.3f,%.3f" % [r.x, r.y])' if v2 else 'print("R:" + JSON.stringify(r))'
        main = ("extends SceneTree\nfunc _init():\n\tvar S = load(\"res://sol.gd\")\n\tvar r\n"
                + "".join(f"\tr = S.{name}({', '.join(c)})\n\t{fmt}\n" for c in calls) + "\tquit(0)\n")
        return {"sol.gd": code, "main.gd": main, "project.godot": 'config_version=5\n[application]\nconfig/name="t"\n'}
    raise ValueError(lang)


# ---------------- ejecución ----------------
_tl = threading.local()


def cs_dir():
    """Un proyecto C# por hilo: `dotnet build` no admite dos compilaciones en el mismo directorio."""
    d = getattr(_tl, "cs", None)
    if d is None:
        d = ROOT / "tools" / f"cs_run_{threading.get_ident()}"
        if not d.exists():
            d.mkdir(parents=True)
            shutil.copy(CS_DIR / "cs_run.csproj", d)
        _tl.cs = d
    return d


def run_cmd(args, cwd, timeout):
    p = subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        out, _ = p.communicate(timeout=timeout)
        return p.returncode, out
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            out, _ = p.communicate(timeout=5)
        except Exception:
            out = ""
        return None, (out or "") + "\n[timeout]"


def execute(lang, files, gd_timeout=30):
    """Ejecuta los ficheros y devuelve (estado, salida): ok | compile_error | runtime_error | timeout."""
    if lang == "csharp":
        d = cs_dir()
        (d / "Program.cs").write_text(files["Program.cs"], encoding="utf-8")
        norestore = ["--no-restore"] if (d / "obj" / "project.assets.json").exists() else []
        rc, out = run_cmd(["dotnet", "build", "-c", "Release", "--nologo", "-v", "q", "-o", "out"] + norestore, d, 120)
        if rc != 0:
            return "compile_error", "\n".join(dict.fromkeys(re.sub(r"\s*\[[^\]]*\.csproj\]", "", re.sub(r"^.*?Program\.cs", "Program.cs", l)) for l in out.splitlines() if "error" in l))[:1500] or out[-1500:]
        rc, out = run_cmd(["dotnet", "out/cs_run.dll"], d, 20)
        return ("timeout" if rc is None else "ok"), out
    with tempfile.TemporaryDirectory() as d:
        for n, c in files.items():
            (pathlib.Path(d) / n).write_text(c, encoding="utf-8")
        if lang == "python":
            rc, out = run_cmd([sys.executable, "-I", "main.py"], d, 15)
        elif lang == "javascript":
            rc, out = run_cmd(["node", "main.js"], d, 15)
        elif lang == "rust":
            rc, out = run_cmd(["rustc", "--edition", "2021", "-O", "main.rs", "-o", "main.exe"], d, 120)
            if rc != 0:
                return "compile_error", out[-1500:]
            rc, out = run_cmd([str(pathlib.Path(d) / "main.exe")], d, 15)
        else:
            rc, out = run_cmd([str(GODOT), "--headless", "--path", ".", "-s", "main.gd"], d, gd_timeout)
            if "SCRIPT ERROR" in out or "Parse Error" in out:
                return "compile_error", "\n".join(l for l in out.splitlines() if "ERROR" in l or "Parse" in l or "at:" in l)[:1500]
            rc = 0 if rc is None and "R:" in out else rc
        return ("timeout" if rc is None else "ok" if rc == 0 else "runtime_error"), out


def _norm(x):
    return re.sub(r"\s+", "", x).replace("-0.000", "0.000")


def evaluate(lang, task, code, which="hid"):
    """Ejecuta `code` contra los casos `vis` o `hid`. Devuelve (todos_ok, [fallos], estado, salida)."""
    cases = task[which] if which == "vis" else task["vis"] + task["hid"]
    state, out = execute(lang, build(lang, task, code, cases))
    got = [l.strip() for l in out.splitlines() if l.strip().startswith("R:")]
    fails = []
    for i, args in enumerate(cases):
        exp = expected(task, args)
        g = got[i] if i < len(got) else "(sin salida)"
        if _norm(g) != _norm(exp):
            fails.append(f"{task['id']}({', '.join(json.dumps(a) for a in args)}) -> obtenido {g[2:] if g.startswith('R:') else g}, esperado {exp[2:]}")
    if state in {"compile_error", "timeout"} or (state == "runtime_error" and not got):
        return False, fails[:3], state, out[-1200:]
    return not fails, fails[:3], state, out[-1200:]


# ---------------- programas libres (agente / MCP) ----------------
FREE_FILE = {"python": "main.py", "javascript": "main.js", "rust": "main.rs", "csharp": "Program.cs", "gdscript": "main.gd"}


def run_free(lang, code):
    """Ejecuta un programa completo con su propio autotest. Devuelve (ok, salida)."""
    files = {FREE_FILE[lang]: code}
    if lang == "gdscript":
        files["project.godot"] = 'config_version=5\n[application]\nconfig/name="t"\n'
    state, out = execute(lang, files, gd_timeout=12)
    out = re.sub(r"^Godot Engine v.*\n", "", out)
    return state == "ok", f"[{state}]\n{out[-2500:]}"


def outputs(lang, task, code, cases):
    """Líneas `R:` que produce `code` sobre `cases` (sin compararlas con nada). None si no compila o no termina."""
    state, out = execute(lang, build(lang, task, code, cases))
    got = [_norm(x.strip()) for x in out.splitlines() if x.strip().startswith("R:")]
    return got if state == "ok" and len(got) == len(cases) else None


def conforms(typ, v):
    """¿Un valor JSON respeta el tipo del parámetro? (para validar casos propuestos por el modelo)"""
    if typ == "int":
        return isinstance(v, int) and not isinstance(v, bool)
    if typ == "float":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if typ == "str":
        return isinstance(v, str) and v.isascii() and all(c.isprintable() for c in v)
    if typ == "v2":
        return isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)
    if typ.startswith("list["):
        return isinstance(v, list) and len(v) <= 12 and all(conforms(typ[5:-1], x) for x in v)
    return False
