"""Tasks with hidden tests and runners for Python, JavaScript, Rust, C# and GDScript (Godot 4.7).

Each task has a Python reference (`ref`) that generates the expected results, so the cases are not
written by hand. The harness prints one `R:<json>` line per case; comparison ignores spaces. The
languages share tasks; the Godot API ones exist only in gdscript and csharp.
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
GODOT = pathlib.Path(os.environ.get("NGM_GODOT") or shutil.which("godot") or "godot")  # Godot 4.7 (.NET) console executable; NGM_GODOT to set the path
# the C# project is written on demand, so a fresh clone needs only the .NET 9 SDK (GodotSharp comes from NuGet)
CSPROJ = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net9.0</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>disable</Nullable>
    <InvariantGlobalization>true</InvariantGlobalization>
    <TieredPGO>false</TieredPGO>
  </PropertyGroup>
  <ItemGroup>
    <PackageReference Include="GodotSharp" Version="4.7.0" />
  </ItemGroup>
</Project>
"""
LANGS = ("python", "javascript", "rust", "csharp", "gdscript")
FENCE = {"python": "python", "javascript": "javascript", "rust": "rust", "csharp": "csharp", "gdscript": "gdscript"}


# ---------------- Python references ----------------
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
    T(id="fizzbuzz", desc="Return the list of strings from 1 to n: 'Fizz' if it is a multiple of 3, 'Buzz' if a multiple of 5, 'FizzBuzz' if both, otherwise the number as text. n=0 gives an empty list.",
      ref=_fizz, types=["int"], ret="json", vis=[[3], [5]], hid=[[1], [15], [0], [20]],
      sig=dict(python="def fizzbuzz(n: int) -> list[str]:", javascript="function fizzbuzz(n)", rust="fn fizzbuzz(n: i64) -> Vec<String>",
               csharp="public static List<string> FizzBuzz(int n)", gdscript="static func fizzbuzz(n: int) -> Array:"), cs="FizzBuzz"),
    T(id="is_palindrome", desc="Tell whether the text is a palindrome, ignoring case and every character that is not a letter or a digit. The empty text is a palindrome.",
      ref=_pal, types=["str"], ret="json", vis=[["Never odd or even"], ["hello"]], hid=[["A man, a plan, a canal: Panama"], [""], ["No lemon, no melon"], ["ab"], ["12321"], ["race a car"]],
      sig=dict(python="def is_palindrome(s: str) -> bool:", javascript="function is_palindrome(s)", rust="fn is_palindrome(s: &str) -> bool",
               csharp="public static bool IsPalindrome(string s)", gdscript="static func is_palindrome(s: String) -> bool:"), cs="IsPalindrome"),
    T(id="two_sum", desc="Given a list of integers and a target, return [i, j] with i<j, the first pair (by i, then by j) whose values add up to the target; empty list if there is none.",
      ref=_two, types=["list[int]", "int"], ret="json", vis=[[[2, 7, 11, 15], 9], [[1, 2, 3], 10]], hid=[[[3, 2, 4], 6], [[3, 3], 6], [[], 0], [[-1, -2, -3, -4, -5], -8], [[0, 4, 3, 0], 0], [[5, 75, 25], 100]],
      sig=dict(python="def two_sum(nums: list[int], target: int) -> list[int]:", javascript="function two_sum(nums, target)", rust="fn two_sum(nums: Vec<i64>, target: i64) -> Vec<i64>",
               csharp="public static int[] TwoSum(int[] nums, int target)", gdscript="static func two_sum(nums: Array, target: int) -> Array:"), cs="TwoSum"),
    T(id="top_words", desc="Return the n most frequent words of the text. A word is a sequence of letters a-z (case-insensitive; any other character separates words). Order: most frequent first and, on ties, alphabetical.",
      ref=_top, types=["str", "int"], ret="json", vis=[["a b a c b a", 2], ["Hello hello, world!", 1]], hid=[["x y z", 5], ["the cat the dog the end cat", 2], ["", 3], ["b b a a c", 3], ["It's it's IT", 2]],
      sig=dict(python="def top_words(text: str, n: int) -> list[str]:", javascript="function top_words(text, n)", rust="fn top_words(text: &str, n: i64) -> Vec<String>",
               csharp="public static List<string> TopWords(string text, int n)", gdscript="static func top_words(text: String, n: int) -> Array:"), cs="TopWords"),
    T(id="merge_intervals", desc="Merge intervals [a,b] that overlap or touch (a <= end of the previous one) and return the list sorted by start. The input list may be unsorted.",
      ref=_merge, types=["list[list[int]]"], ret="json", vis=[[[[1, 3], [2, 6], [8, 10]]], [[[1, 4], [4, 5]]]], hid=[[[]], [[[5, 7], [1, 2], [2, 4]]], [[[1, 10], [2, 3]]], [[[1, 2], [4, 5]]], [[[3, 4], [1, 2], [2, 3], [10, 12], [11, 15]]]],
      sig=dict(python="def merge_intervals(iv: list[list[int]]) -> list[list[int]]:", javascript="function merge_intervals(iv)", rust="fn merge_intervals(iv: Vec<Vec<i64>>) -> Vec<Vec<i64>>",
               csharp="public static int[][] MergeIntervals(int[][] iv)", gdscript="static func merge_intervals(iv: Array) -> Array:"), cs="MergeIntervals"),
    T(id="roman_to_int", desc="Convert a valid Roman numeral (I V X L C D M, with subtractive forms such as IV or CM) to an integer.",
      ref=_roman, types=["str"], ret="json", vis=[["III"], ["IV"]], hid=[["LVIII"], ["MCMXCIV"], ["IX"], ["XLII"], ["MMXXIV"], ["CDXLIV"]],
      sig=dict(python="def roman_to_int(s: str) -> int:", javascript="function roman_to_int(s)", rust="fn roman_to_int(s: &str) -> i64",
               csharp="public static int RomanToInt(string s)", gdscript="static func roman_to_int(s: String) -> int:"), cs="RomanToInt"),
    T(id="balanced", desc="Tell whether the parentheses (), brackets [] and braces {} in the text are balanced and properly nested. Any other character is ignored. The empty text is balanced.",
      ref=_bal, types=["str"], ret="json", vis=[["([]){}"], ["(]"]], hid=[[""], ["((("], ["a(b[c]{d}e)f"], ["{[}]"], [")("], ["[({})]"], ["(()"]],
      sig=dict(python="def balanced(s: str) -> bool:", javascript="function balanced(s)", rust="fn balanced(s: &str) -> bool",
               csharp="public static bool Balanced(string s)", gdscript="static func balanced(s: String) -> bool:"), cs="Balanced"),
    T(id="gcd_list", desc="Return the greatest common divisor of all the non-negative integers in the list. An empty list returns 0; the GCD of [0, x] is x.",
      ref=_gcd, types=["list[int]"], ret="json", vis=[[[12, 18]], [[7]]], hid=[[[]], [[0, 5]], [[24, 36, 60]], [[17, 31]], [[100, 75, 50, 25]], [[0, 0]]],
      sig=dict(python="def gcd_list(nums: list[int]) -> int:", javascript="function gcd_list(nums)", rust="fn gcd_list(nums: Vec<i64>) -> i64",
               csharp="public static int GcdList(int[] nums)", gdscript="static func gcd_list(nums: Array) -> int:"), cs="GcdList"),
    # --- Godot API (gdscript and csharp only) ---
    T(id="limit_vec", langs=("gdscript", "csharp"), desc="Return the vector `v` with its length limited to `max_len`: if it is already shorter return it unchanged, otherwise scale it to length `max_len` keeping its direction.",
      ref=_limit, types=["v2", "float"], ret="v2", vis=[[[3, 4], 2.0], [[1, 1], 5.0]], hid=[[[0, 0], 1.0], [[-6, 8], 5.0], [[0.5, 0], 0.25], [[3, -4], 10.0]],
      sig=dict(gdscript="static func limit_vec(v: Vector2, max_len: float) -> Vector2:", csharp="public static Vector2 LimitVec(Vector2 v, float maxLen)"), cs="LimitVec"),
    T(id="rotate_around", langs=("gdscript", "csharp"), desc="Rotate the point `p` around the point `c` by an angle in DEGREES (Godot's positive direction: x' = x·cos − y·sin, y' = x·sin + y·cos on the vector p−c) and return the resulting point.",
      ref=_rot, types=["v2", "v2", "float"], ret="v2", vis=[[[1, 0], [0, 0], 90.0], [[2, 1], [1, 1], 180.0]], hid=[[[3, 4], [1, 2], 45.0], [[0, 0], [0, 0], 30.0], [[5, 5], [2, 2], -90.0], [[1, 1], [0, 0], 360.0]],
      sig=dict(gdscript="static func rotate_around(p: Vector2, c: Vector2, deg: float) -> Vector2:", csharp="public static Vector2 RotateAround(Vector2 p, Vector2 c, float deg)"), cs="RotateAround"),
    T(id="move_toward_vec", langs=("gdscript", "csharp"), desc="Move `cur` towards `target` by at most `step` units without overshooting: if the distance is <= step return `target`.",
      ref=_toward, types=["v2", "v2", "float"], ret="v2", vis=[[[0, 0], [10, 0], 3.0], [[0, 0], [1, 1], 5.0]], hid=[[[0, 0], [3, 4], 2.5], [[5, 5], [5, 5], 1.0], [[-2, 1], [4, -7], 4.0], [[1, 1], [1, 3], 2.0]],
      sig=dict(gdscript="static func move_toward_vec(cur: Vector2, target: Vector2, step: float) -> Vector2:", csharp="public static Vector2 MoveTowardVec(Vector2 cur, Vector2 target, float step)"), cs="MoveTowardVec"),
    T(id="wrap_index", langs=("gdscript", "csharp"), desc="Return `i` wrapped circularly into the range [0, n), also for negative indices (modulo always non-negative). n > 0.",
      ref=_wrap, types=["int", "int"], ret="json", vis=[[5, 3], [-1, 4]], hid=[[0, 5], [-7, 3], [12, 12], [-12, 12], [100, 7], [-1, 1]],
      sig=dict(gdscript="static func wrap_index(i: int, n: int) -> int:", csharp="public static int WrapIndex(int i, int n)"), cs="WrapIndex"),
    T(id="snap_to_grid", langs=("gdscript", "csharp"), desc="Round each component of `v` to the nearest multiple of `cell` (cell > 0) and return the vector.",
      ref=_snap, types=["v2", "float"], ret="v2", vis=[[[13, 27], 10.0], [[4, 6], 8.0]], hid=[[[0, 0], 16.0], [[-13, -27], 10.0], [[7.4, 7.6], 2.0], [[100, 1], 32.0]],
      sig=dict(gdscript="static func snap_to_grid(v: Vector2, cell: float) -> Vector2:", csharp="public static Vector2 SnapToGrid(Vector2 v, float cell)"), cs="SnapToGrid"),
]

# ---------------- validation set (hold-out): never used to tune anything ----------------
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
    T(id="count_vowels", set="holdout", desc="Count the vowels a, e, i, o, u (case-insensitive) in the text. Accented vowels do not count.", ref=_vowels, types=["str"], ret="json",
      vis=[["Hello World"], ["xyz"]], hid=[[""], ["AEIOU"], ["Programming Language"], ["rhythm"], ["Queue"]],
      sig=_S("def count_vowels(s: str) -> int:", "function count_vowels(s)", "fn count_vowels(s: &str) -> i64", "public static int CountVowels(string s)", "static func count_vowels(s: String) -> int:"), cs="CountVowels"),
    T(id="max_subarray", set="holdout", desc="Return the largest sum of a NON-empty contiguous subarray of the list. An empty list returns 0.", ref=_maxsub, types=["list[int]"], ret="json",
      vis=[[[1, -2, 3, 4, -1]], [[-3, -1, -2]]], hid=[[[]], [[5]], [[-2, 1, -3, 4, -1, 2, 1, -5, 4]], [[1, 2, 3]], [[0, 0]], [[-1, -1, 5, -1]]],
      sig=_S("def max_subarray(nums: list[int]) -> int:", "function max_subarray(nums)", "fn max_subarray(nums: Vec<i64>) -> i64", "public static int MaxSubarray(int[] nums)", "static func max_subarray(nums: Array) -> int:"), cs="MaxSubarray"),
    T(id="rotate_list", set="holdout", desc="Rotate the list k positions to the right (the last element moves to the front). k may be larger than the length or negative (then it rotates to the left). An empty list returns an empty list.", ref=_rot_list, types=["list[int]", "int"], ret="json",
      vis=[[[1, 2, 3, 4, 5], 2], [[1, 2], 0]], hid=[[[], 3], [[1, 2, 3], 4], [[1, 2, 3, 4], -1], [[7], 5], [[1, 2, 3], 3], [[1, 2, 3, 4, 5], -7]],
      sig=_S("def rotate_list(nums: list[int], k: int) -> list[int]:", "function rotate_list(nums, k)", "fn rotate_list(nums: Vec<i64>, k: i64) -> Vec<i64>", "public static int[] RotateList(int[] nums, int k)", "static func rotate_list(nums: Array, k: int) -> Array:"), cs="RotateList"),
    T(id="dedupe_sorted", set="holdout", desc="Return the distinct values of the list sorted from smallest to largest.", ref=lambda n: sorted(set(n)), types=["list[int]"], ret="json",
      vis=[[[3, 1, 3, 2]], [[5, 5]]], hid=[[[]], [[1]], [[-1, -1, 0, 0, 2]], [[9, 8, 7, 8, 9]], [[0]]],
      sig=_S("def dedupe_sorted(nums: list[int]) -> list[int]:", "function dedupe_sorted(nums)", "fn dedupe_sorted(nums: Vec<i64>) -> Vec<i64>", "public static int[] DedupeSorted(int[] nums)", "static func dedupe_sorted(nums: Array) -> Array:"), cs="DedupeSorted"),
    T(id="is_anagram", set="holdout", desc="Tell whether two texts are anagrams ignoring case and spaces (same letters with the same frequency).", ref=_anagram, types=["str", "str"], ret="json",
      vis=[["Listen", "Silent"], ["abc", "abd"]], hid=[["", ""], ["Dormitory", "dirty room"], ["a", "aa"], ["School master", "The classroom"], ["Hello", "World"]],
      sig=_S("def is_anagram(a: str, b: str) -> bool:", "function is_anagram(a, b)", "fn is_anagram(a: &str, b: &str) -> bool", "public static bool IsAnagram(string a, string b)", "static func is_anagram(a: String, b: String) -> bool:"), cs="IsAnagram"),
    T(id="common_prefix", set="holdout", desc="Return the longest common prefix of the two texts (case-sensitive). If there is none, the empty text.", ref=_prefix, types=["str", "str"], ret="json",
      vis=[["flower", "flow"], ["dog", "cat"]], hid=[["", "abc"], ["same", "same"], ["interview", "internet"], ["a", "ab"], ["Abc", "abc"]],
      sig=_S("def common_prefix(a: str, b: str) -> str:", "function common_prefix(a, b)", "fn common_prefix(a: &str, b: &str) -> String", "public static string CommonPrefix(string a, string b)", "static func common_prefix(a: String, b: String) -> String:"), cs="CommonPrefix"),
    T(id="to_binary", set="holdout", desc="Return the binary representation of the integer n >= 0 as text, without prefix or leading zeros. 0 returns \"0\".", ref=lambda n: bin(n)[2:], types=["int"], ret="json",
      vis=[[5], [0]], hid=[[1], [8], [255], [1024], [6], [37]],
      sig=_S("def to_binary(n: int) -> str:", "function to_binary(n)", "fn to_binary(n: i64) -> String", "public static string ToBinary(int n)", "static func to_binary(n: int) -> String:"), cs="ToBinary"),
    T(id="second_largest", set="holdout", desc="Return the second LARGEST DISTINCT value of the list; -1 if there are fewer than two distinct values.", ref=_second, types=["list[int]"], ret="json",
      vis=[[[1, 3, 2]], [[4, 4]]], hid=[[[]], [[7]], [[5, 5, 4]], [[-1, -5, -3]], [[2, 2, 3, 3]], [[10, 9, 8, 10]]],
      sig=_S("def second_largest(nums: list[int]) -> int:", "function second_largest(nums)", "fn second_largest(nums: Vec<i64>) -> i64", "public static int SecondLargest(int[] nums)", "static func second_largest(nums: Array) -> int:"), cs="SecondLargest"),
    T(id="caesar", set="holdout", desc="Caesar cipher: shift each ASCII letter (a-z, A-Z) `shift` positions in the alphabet with wrap-around, keeping upper/lower case. Everything else is unchanged. shift may be negative or greater than 26.", ref=_caesar, types=["str", "int"], ret="json",
      vis=[["abc", 1], ["Zz", 1]], hid=[["Hello, World!", 3], ["xyz", 3], ["abc", -1], ["abc", 27], ["", 5], ["Attack at dawn", -30]],
      sig=_S("def caesar(s: str, shift: int) -> str:", "function caesar(s, shift)", "fn caesar(s: &str, shift: i64) -> String", "public static string Caesar(string s, int shift)", "static func caesar(s: String, shift: int) -> String:"), cs="Caesar"),
    T(id="pascal_row", set="holdout", desc="Return row n (starting at n=0, which is [1]) of Pascal's triangle.", ref=_pascal, types=["int"], ret="json",
      vis=[[0], [3]], hid=[[1], [2], [5], [8], [10]],
      sig=_S("def pascal_row(n: int) -> list[int]:", "function pascal_row(n)", "fn pascal_row(n: i64) -> Vec<i64>", "public static int[] PascalRow(int n)", "static func pascal_row(n: int) -> Array:"), cs="PascalRow"),
    T(id="bounce", set="holdout", langs=("gdscript", "csharp"), desc="Bounce the vector `v` off a surface with UNIT normal `normal` and return the resulting reflected vector (the component against the normal is inverted).", ref=_bounce, types=["v2", "v2"], ret="v2",
      vis=[[[1, -1], [0, 1]], [[3, 0], [-1, 0]]], hid=[[[2, 5], [0, -1]], [[1, 1], [0.6, 0.8]], [[0, 0], [1, 0]], [[-4, 2], [1, 0]]],
      sig=dict(gdscript="static func bounce(v: Vector2, normal: Vector2) -> Vector2:", csharp="public static Vector2 Bounce(Vector2 v, Vector2 normal)"), cs="Bounce"),
    T(id="direction_to", set="holdout", langs=("gdscript", "csharp"), desc="Return the unit vector pointing from `a` towards `b`. If a and b are the same point return (0, 0).", ref=_dir_to, types=["v2", "v2"], ret="v2",
      vis=[[[0, 0], [3, 4]], [[1, 1], [1, 1]]], hid=[[[2, 3], [2, 10]], [[-1, -1], [4, 11]], [[5, 0], [0, 0]], [[0, 0], [0, -7]]],
      sig=dict(gdscript="static func direction_to(a: Vector2, b: Vector2) -> Vector2:", csharp="public static Vector2 DirectionTo(Vector2 a, Vector2 b)"), cs="DirectionTo"),
    T(id="lerp_vec", set="holdout", langs=("gdscript", "csharp"), desc="Linear interpolation between the vectors `a` and `b` with weight `t` (t=0 gives a, t=1 gives b; t may fall outside [0,1]).", ref=_lerp, types=["v2", "v2", "float"], ret="v2",
      vis=[[[0, 0], [10, 20], 0.5], [[1, 1], [3, 5], 0.0]], hid=[[[0, 0], [10, 10], 1.0], [[2, -2], [-2, 2], 0.25], [[1, 2], [3, 4], 1.5], [[5, 5], [5, 5], 0.7]],
      sig=dict(gdscript="static func lerp_vec(a: Vector2, b: Vector2, t: float) -> Vector2:", csharp="public static Vector2 LerpVec(Vector2 a, Vector2 b, float t)"), cs="LerpVec"),
    T(id="clamp_vec", set="holdout", langs=("gdscript", "csharp"), desc="Clamp each component of `v` to the range [lo, hi] component by component (lo.x <= hi.x and lo.y <= hi.y).", ref=_clampv, types=["v2", "v2", "v2"], ret="v2",
      vis=[[[5, -5], [0, 0], [3, 3]], [[1, 1], [0, 0], [2, 2]]], hid=[[[-1, 10], [0, 0], [4, 4]], [[2.5, 2.5], [1, 1], [2, 3]], [[0, 0], [-1, -1], [1, 1]], [[9, 9], [9, 9], [9, 9]]],
      sig=dict(gdscript="static func clamp_vec(v: Vector2, lo: Vector2, hi: Vector2) -> Vector2:", csharp="public static Vector2 ClampVec(Vector2 v, Vector2 lo, Vector2 hi)"), cs="ClampVec"),
    T(id="sign_vec", set="holdout", langs=("gdscript", "csharp"), desc="Return a vector with the sign of each component of `v`: -1, 0 or 1.", ref=_signv, types=["v2"], ret="v2",
      vis=[[[3, -4]], [[0, 0]]], hid=[[[-0.5, 2.5]], [[7, 0]], [[0, -9]], [[-1, -1]]],
      sig=dict(gdscript="static func sign_vec(v: Vector2) -> Vector2:", csharp="public static Vector2 SignVec(Vector2 v)"), cs="SignVec"),
]

# ---------------- holdout2: created BEFORE adding the syntax cards ----------------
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
    T(id="chunk_list", set="holdout2", desc="Split the list into consecutive chunks of size `size` (the last one may be shorter). size >= 1. An empty list returns an empty list.", ref=_chunk, types=["list[int]", "int"], ret="json",
      vis=[[[1, 2, 3, 4, 5], 2], [[1, 2], 5]], hid=[[[], 3], [[1, 2, 3, 4], 2], [[1, 2, 3], 1], [[1, 2, 3, 4, 5, 6, 7], 3], [[9], 1]],
      sig=_S("def chunk_list(nums: list[int], size: int) -> list[list[int]]:", "function chunk_list(nums, size)", "fn chunk_list(nums: Vec<i64>, size: i64) -> Vec<Vec<i64>>", "public static int[][] ChunkList(int[] nums, int size)", "static func chunk_list(nums: Array, size: int) -> Array:"), cs="ChunkList"),
    T(id="digit_sum", set="holdout2", desc="Sum of the decimal digits of the integer n >= 0.", ref=_dsum, types=["int"], ret="json",
      vis=[[123], [0]], hid=[[9], [10], [999], [1000000], [4096], [58]],
      sig=_S("def digit_sum(n: int) -> int:", "function digit_sum(n)", "fn digit_sum(n: i64) -> i64", "public static int DigitSum(int n)", "static func digit_sum(n: int) -> int:"), cs="DigitSum"),
    T(id="is_prime", set="holdout2", desc="Tell whether the integer n is prime. Numbers below 2 are not prime.", ref=_prime, types=["int"], ret="json",
      vis=[[7], [8]], hid=[[0], [1], [2], [3], [4], [97], [100], [7919], [-5]],
      sig=_S("def is_prime(n: int) -> bool:", "function is_prime(n)", "fn is_prime(n: i64) -> bool", "public static bool IsPrime(int n)", "static func is_prime(n: int) -> bool:"), cs="IsPrime"),
    T(id="reverse_words", set="holdout2", desc="Reverse the order of the words in the text (words separated by one or more spaces) and join them with a single space. With no words return the empty text.", ref=_revw, types=["str"], ret="json",
      vis=[["hello cruel world"], ["one"]], hid=[[""], ["  a   b  "], ["the sky is blue"], ["x y"], ["   "]],
      sig=_S("def reverse_words(s: str) -> str:", "function reverse_words(s)", "fn reverse_words(s: &str) -> String", "public static string ReverseWords(string s)", "static func reverse_words(s: String) -> String:"), cs="ReverseWords"),
    T(id="count_char", set="holdout2", desc="Count how many times the character `c` (text of length 1) appears in `s`, case-sensitive.", ref=lambda s, c: s.count(c), types=["str", "str"], ret="json",
      vis=[["banana", "a"], ["hello", "z"]], hid=[["", "a"], ["aAaA", "a"], ["mississippi", "s"], ["xxxx", "x"], ["a b c", " "]],
      sig=_S("def count_char(s: str, c: str) -> int:", "function count_char(s, c)", "fn count_char(s: &str, c: &str) -> i64", "public static int CountChar(string s, string c)", "static func count_char(s: String, c: String) -> int:"), cs="CountChar"),
    T(id="fib", set="holdout2", desc="The n-th Fibonacci number with fib(0)=0 and fib(1)=1. 0 <= n <= 40.", ref=_fib, types=["int"], ret="json",
      vis=[[0], [10]], hid=[[1], [2], [5], [20], [30], [40]],
      sig=_S("def fib(n: int) -> int:", "function fib(n)", "fn fib(n: i64) -> i64", "public static int Fib(int n)", "static func fib(n: int) -> int:"), cs="Fib"),
    T(id="middle", set="holdout2", desc="Sort the list from smallest to largest and return the element at position len/2 (integer division). An empty list returns 0.", ref=_middle, types=["list[int]"], ret="json",
      vis=[[[3, 1, 2]], [[5, 5, 1, 1]]], hid=[[[]], [[7]], [[4, 1]], [[9, 3, 6, 1, 8]], [[-2, -9, 0, 4]], [[2, 2, 2]]],
      sig=_S("def middle(nums: list[int]) -> int:", "function middle(nums)", "fn middle(nums: Vec<i64>) -> i64", "public static int Middle(int[] nums)", "static func middle(nums: Array) -> int:"), cs="Middle"),
    T(id="title_case", set="holdout2", desc="Capitalize the first letter of each word (separated by one space) and lowercase the rest. Keep the spaces as they are.", ref=_title, types=["str"], ret="json",
      vis=[["hello world"], ["PYTHON"]], hid=[[""], ["a"], ["tHE quick bROWN fox"], ["two  spaces"], ["yes It"]],
      sig=_S("def title_case(s: str) -> str:", "function title_case(s)", "fn title_case(s: &str) -> String", "public static string TitleCase(string s)", "static func title_case(s: String) -> String:"), cs="TitleCase"),
    T(id="perp_vec", set="holdout2", langs=("gdscript", "csharp"), desc="Return the vector perpendicular to `v` with x'=v.y and y'=-v.x.", ref=_perp, types=["v2"], ret="v2",
      vis=[[[1, 0]], [[0, 2]]], hid=[[[3, 4]], [[-1, 5]], [[0, 0]], [[2.5, -1.5]]],
      sig=dict(gdscript="static func perp_vec(v: Vector2) -> Vector2:", csharp="public static Vector2 PerpVec(Vector2 v)"), cs="PerpVec"),
    T(id="reflect_vec", set="holdout2", langs=("gdscript", "csharp"), desc="Reflect `v` across a plane with UNIT normal `n`: result = 2·n·(v·n) − v.", ref=_reflect, types=["v2", "v2"], ret="v2",
      vis=[[[1, 1], [0, 1]], [[2, 0], [1, 0]]], hid=[[[3, -2], [0, 1]], [[1, 2], [0.6, 0.8]], [[0, 0], [1, 0]], [[-4, 1], [0, -1]]],
      sig=dict(gdscript="static func reflect_vec(v: Vector2, n: Vector2) -> Vector2:", csharp="public static Vector2 ReflectVec(Vector2 v, Vector2 n)"), cs="ReflectVec"),
    T(id="scale_to_length", set="holdout2", langs=("gdscript", "csharp"), desc="Return `v` rescaled to have length `len`, keeping its direction. If v is the zero vector return (0, 0).", ref=_scale_len, types=["v2", "float"], ret="v2",
      vis=[[[3, 4], 10.0], [[0, 0], 5.0]], hid=[[[0, 2], 1.0], [[-3, 4], 2.5], [[1, 1], 0.0], [[6, 8], 5.0]],
      sig=dict(gdscript="static func scale_to_length(v: Vector2, len: float) -> Vector2:", csharp="public static Vector2 ScaleToLength(Vector2 v, float len)"), cs="ScaleToLength"),
]

for _t in TASKS:
    _t.setdefault("langs", LANGS)
    _t.setdefault("set", "dev")


def tasks_for(lang, which="all"):
    return [t for t in TASKS if lang in t["langs"] and which in ("all", t["set"])]


# ---------------- literals and harness ----------------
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
    """Return {filename: content} with the model's solution and the harness."""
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


# ---------------- running ----------------
_tl = threading.local()


def cs_dir():
    """One C# project per thread: `dotnet build` does not allow two builds in the same directory."""
    d = getattr(_tl, "cs", None)
    if d is None:
        d = ROOT / "tools" / f"cs_run_{threading.get_ident()}"
        d.mkdir(parents=True, exist_ok=True)
        project = d / "cs_run.csproj"
        if not project.exists() or project.read_text(encoding="utf-8") != CSPROJ:
            project.write_text(CSPROJ, encoding="utf-8")
            (d / "obj" / "project.assets.json").unlink(missing_ok=True)  # restore again
        _tl.cs = d
    return d


def run_cmd(args, cwd, timeout):
    p = subprocess.Popen(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env={**os.environ, "DOTNET_CLI_UI_LANGUAGE": "en"})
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
    """Run the files and return (state, output): ok | compile_error | runtime_error | timeout."""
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
    """Run `code` against the `vis` or `hid` cases. Return (all_ok, [failures], state, output)."""
    cases = task[which] if which == "vis" else task["vis"] + task["hid"]
    state, out = execute(lang, build(lang, task, code, cases))
    got = [l.strip() for l in out.splitlines() if l.strip().startswith("R:")]
    fails = []
    for i, args in enumerate(cases):
        exp = expected(task, args)
        g = got[i] if i < len(got) else "(no output)"
        if _norm(g) != _norm(exp):
            fails.append(f"{task['id']}({', '.join(json.dumps(a) for a in args)}) -> got {g[2:] if g.startswith('R:') else g}, expected {exp[2:]}")
    if state in {"compile_error", "timeout"} or (state == "runtime_error" and not got):
        return False, fails[:3], state, out[-1200:]
    return not fails, fails[:3], state, out[-1200:]


# ---------------- free programs (agent / MCP) ----------------
FREE_FILE = {"python": "main.py", "javascript": "main.js", "rust": "main.rs", "csharp": "Program.cs", "gdscript": "main.gd"}


def run_free(lang, code):
    """Run a complete program with its own self-test. Return (ok, output)."""
    files = {FREE_FILE[lang]: code}
    if lang == "gdscript":
        files["project.godot"] = 'config_version=5\n[application]\nconfig/name="t"\n'
    state, out = execute(lang, files, gd_timeout=12)
    out = re.sub(r"^Godot Engine v.*\n", "", out)
    return state == "ok", f"[{state}]\n{out[-2500:]}"


def outputs(lang, task, code, cases):
    """`R:` lines that `code` produces on `cases` (compared with nothing). None if it does not compile or does not finish."""
    state, out = execute(lang, build(lang, task, code, cases))
    got = [_norm(x.strip()) for x in out.splitlines() if x.strip().startswith("R:")]
    return got if state == "ok" and len(got) == len(cases) else None


def conforms(typ, v):
    """Does a JSON value respect the parameter type? (to validate cases proposed by the model)"""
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
