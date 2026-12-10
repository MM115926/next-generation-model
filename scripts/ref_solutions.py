"""Soluciones de referencia escritas a mano para validar el arnés de langs.py (no las ve el modelo).

Si una referencia falla, el culpable es el arnés o la propia referencia, no el modelo.
"""
PY = '''
def fizzbuzz(n):
    return ["FizzBuzz" if i % 15 == 0 else "Fizz" if i % 3 == 0 else "Buzz" if i % 5 == 0 else str(i) for i in range(1, n + 1)]
def is_palindrome(s):
    t = [c.lower() for c in s if c.isalnum()]
    return t == t[::-1]
def two_sum(nums, target):
    seen = []
    for j in range(len(nums)):
        for i in range(j):
            if nums[i] + nums[j] == target:
                seen.append((i, j))
    return list(min(seen)) if seen else []
def top_words(text, n):
    import re, collections
    c = collections.Counter(re.findall("[a-z]+", text.lower()))
    return [w for w, _ in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:n]]
def merge_intervals(iv):
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out
def roman_to_int(s):
    v = dict(I=1, V=5, X=10, L=50, C=100, D=500, M=1000)
    return sum(-v[c] if i + 1 < len(s) and v[c] < v[s[i + 1]] else v[c] for i, c in enumerate(s))
def balanced(s):
    st = []
    for c in s:
        if c in "([{": st.append(c)
        elif c in ")]}":
            if not st or "([{"[")]}".index(c)] != st.pop(): return False
    return not st
def gcd_list(nums):
    from math import gcd
    g = 0
    for x in nums: g = gcd(g, x)
    return g
'''

JS = '''
function fizzbuzz(n){const r=[];for(let i=1;i<=n;i++)r.push(i%15==0?"FizzBuzz":i%3==0?"Fizz":i%5==0?"Buzz":String(i));return r}
function is_palindrome(s){const t=[...s.toLowerCase()].filter(c=>/[a-z0-9]/.test(c));return t.join("")===t.reverse().join("")}
function two_sum(nums,target){for(let i=0;i<nums.length;i++)for(let j=i+1;j<nums.length;j++)if(nums[i]+nums[j]===target)return [i,j];return []}
function top_words(text,n){const c={};for(const w of text.toLowerCase().match(/[a-z]+/g)||[])c[w]=(c[w]||0)+1;return Object.entries(c).sort((a,b)=>b[1]-a[1]||(a[0]<b[0]?-1:1)).slice(0,n).map(x=>x[0])}
function merge_intervals(iv){const s=iv.map(p=>[...p]).sort((a,b)=>a[0]-b[0]);const o=[];for(const p of s){if(o.length&&p[0]<=o[o.length-1][1])o[o.length-1][1]=Math.max(o[o.length-1][1],p[1]);else o.push(p)}return o}
function roman_to_int(s){const v={I:1,V:5,X:10,L:50,C:100,D:500,M:1000};let t=0;for(let i=0;i<s.length;i++)t+=(i+1<s.length&&v[s[i]]<v[s[i+1]])?-v[s[i]]:v[s[i]];return t}
function balanced(s){const st=[],m={")":"(","]":"[","}":"{"};for(const c of s){if("([{".includes(c))st.push(c);else if(c in m){if(st.pop()!==m[c])return false}}return st.length===0}
function gcd_list(nums){const g=(a,b)=>b?g(b,a%b):a;return nums.reduce((a,x)=>g(a,x),0)}
'''

RS = '''
fn fizzbuzz(n: i64) -> Vec<String> { (1..=n).map(|i| if i % 15 == 0 { "FizzBuzz".to_string() } else if i % 3 == 0 { "Fizz".to_string() } else if i % 5 == 0 { "Buzz".to_string() } else { i.to_string() }).collect() }
fn is_palindrome(s: &str) -> bool { let t: Vec<char> = s.chars().filter(|c| c.is_alphanumeric()).map(|c| c.to_ascii_lowercase()).collect(); t.iter().eq(t.iter().rev()) }
fn two_sum(nums: Vec<i64>, target: i64) -> Vec<i64> { for i in 0..nums.len() { for j in i + 1..nums.len() { if nums[i] + nums[j] == target { return vec![i as i64, j as i64]; } } } vec![] }
fn merge_intervals(mut iv: Vec<Vec<i64>>) -> Vec<Vec<i64>> { iv.sort(); let mut out: Vec<Vec<i64>> = vec![]; for p in iv { if let Some(l) = out.last_mut() { if p[0] <= l[1] { if p[1] > l[1] { l[1] = p[1]; } continue; } } out.push(p); } out }
fn gcd_list(nums: Vec<i64>) -> i64 { fn g(a: i64, b: i64) -> i64 { if b == 0 { a } else { g(b, a % b) } } nums.into_iter().fold(0, g) }
'''

CS = '''
using System.Linq;
public static class Solution {
  public static List<string> FizzBuzz(int n){ var r=new List<string>(); for(int i=1;i<=n;i++) r.Add(i%15==0?"FizzBuzz":i%3==0?"Fizz":i%5==0?"Buzz":i.ToString()); return r; }
  public static bool IsPalindrome(string s){ var t=s.Where(char.IsLetterOrDigit).Select(char.ToLower).ToArray(); return t.SequenceEqual(t.Reverse()); }
  public static int[] TwoSum(int[] a,int target){ for(int i=0;i<a.Length;i++) for(int j=i+1;j<a.Length;j++) if(a[i]+a[j]==target) return new[]{i,j}; return new int[0]; }
  public static int[][] MergeIntervals(int[][] iv){ var o=new List<int[]>(); foreach(var p in iv.OrderBy(p=>p[0]).Select(p=>new[]{p[0],p[1]})){ if(o.Count>0 && p[0]<=o[^1][1]) o[^1][1]=Math.Max(o[^1][1],p[1]); else o.Add(p);} return o.ToArray(); }
  public static int GcdList(int[] nums){ int g=0; foreach(var x in nums){ int a=g,b=x; while(b!=0){var t=a%b;a=b;b=t;} g=a;} return g; }
  public static Vector2 LimitVec(Vector2 v,float m) => v.LimitLength(m);
  public static Vector2 RotateAround(Vector2 p,Vector2 c,float deg) => (p-c).Rotated(Mathf.DegToRad(deg))+c;
  public static Vector2 MoveTowardVec(Vector2 cur,Vector2 t,float step) => cur.MoveToward(t,step);
  public static int WrapIndex(int i,int n) => Mathf.PosMod(i,n);
  public static Vector2 SnapToGrid(Vector2 v,float cell) => v.Snapped(new Vector2(cell,cell));
}
'''

GD = '''extends RefCounted
static func fizzbuzz(n: int) -> Array:
	var r := []
	for i in range(1, n + 1):
		if i % 15 == 0: r.append("FizzBuzz")
		elif i % 3 == 0: r.append("Fizz")
		elif i % 5 == 0: r.append("Buzz")
		else: r.append(str(i))
	return r
static func is_palindrome(s: String) -> bool:
	var t := ""
	for c in s.to_lower():
		if (c >= "a" and c <= "z") or (c >= "0" and c <= "9"):
			t += c
	var n := t.length()
	for i in range(n / 2):
		if t[i] != t[n - 1 - i]:
			return false
	return true
static func two_sum(nums: Array, target: int) -> Array:
	for i in nums.size():
		for j in range(i + 1, nums.size()):
			if nums[i] + nums[j] == target:
				return [i, j]
	return []
static func merge_intervals(iv: Array) -> Array:
	var s := iv.duplicate()
	s.sort_custom(func(a, b): return a[0] < b[0])
	var out := []
	for p in s:
		if out.size() > 0 and p[0] <= out[-1][1]:
			out[-1][1] = max(out[-1][1], p[1])
		else:
			out.append([p[0], p[1]])
	return out
static func _g(a: int, b: int) -> int:
	while b != 0:
		var t := a % b
		a = b
		b = t
	return a
static func gcd_list(nums: Array) -> int:
	var g := 0
	for x in nums:
		g = _g(g, x)
	return g
static func limit_vec(v: Vector2, max_len: float) -> Vector2:
	return v.limit_length(max_len)
static func rotate_around(p: Vector2, c: Vector2, deg: float) -> Vector2:
	return (p - c).rotated(deg_to_rad(deg)) + c
static func move_toward_vec(cur: Vector2, target: Vector2, step: float) -> Vector2:
	return cur.move_toward(target, step)
static func wrap_index(i: int, n: int) -> int:
	return posmod(i, n)
static func snap_to_grid(v: Vector2, cell: float) -> Vector2:
	return v.snapped(Vector2(cell, cell))
'''

REF = {"python": PY, "javascript": JS, "rust": RS, "csharp": CS, "gdscript": GD}
# tareas cubiertas por referencia en cada lenguaje
COVER = {
    "python": ["fizzbuzz", "is_palindrome", "two_sum", "top_words", "merge_intervals", "roman_to_int", "balanced", "gcd_list"],
    "javascript": ["fizzbuzz", "is_palindrome", "two_sum", "top_words", "merge_intervals", "roman_to_int", "balanced", "gcd_list"],
    "rust": ["fizzbuzz", "is_palindrome", "two_sum", "merge_intervals", "gcd_list"],
    "csharp": ["fizzbuzz", "is_palindrome", "two_sum", "merge_intervals", "gcd_list", "limit_vec", "rotate_around", "move_toward_vec", "wrap_index", "snap_to_grid"],
    "gdscript": ["fizzbuzz", "is_palindrome", "two_sum", "merge_intervals", "gcd_list", "limit_vec", "rotate_around", "move_toward_vec", "wrap_index", "snap_to_grid"],
}
