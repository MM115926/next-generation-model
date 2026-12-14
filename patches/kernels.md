# CUDA kernels for Qwen3-Coder-30B-A3B (b13145): results per version

Sources in `tools/llama_src`, binaries in `tools/llama_build/bin_kN`, diffs in `tools/patches/kN.patch`.
Short oracle: `tools/oraculo_moe.py` (3 prompts × 400 tokens, temperature 0) against the unchanged self-build (bin_v0).
Long oracle: `tools/oraculo_largo.py` against `tools/oraculo/largo_v0.json`.

## Versions

| Version | Change | Kernels/token | Short oracle | Long oracle |
|---|---|---|---|---|
| v0 | unchanged self-build | 1494 | reference | reference |
| k1 | mmvq table for Blackwell: 4 rows per block (gate/up and q without fusion), 1 in the fused one | 1494 | IDENTICAL | IDENTICAL |
| k2 | k1 + small_k kernel with one row per warp for down (Q4_K/Q6_K, K=768), sum with `__fadd_rn` | 1494 | IDENTICAL | IDENTICAL |
| k3 | k2 (1 row per warp) + cache of the q8_1 quantization of src1 across mmvq of the same input | 1362 | IDENTICAL | IDENTICAL |
| k4 | k3 + rms_norm·mul and fwht already write the q8_1 of their output when a nearby mmvq reads it | 1253 | IDENTICAL | IDENTICAL |
| k5 | k4 + the K fwht writes the q8_0 row of the KV cache (its set_rows is skipped) | 1205 | IDENTICAL | IDENTICAL |

Note: bin_k2 is the 8-rows-per-warp variant (the one that passed the oracle); k3 and later use 1 row per warp.
The exact diff of k3 was not saved separately: it is contained in k4.patch (k4 changes the cache key and adds the producers).

## Kernel time (nsys, idle machine)

| Version | Busy (union) µs/token | Kernels/token | lm_head µs (state reference) |
|---|---|---|---|
| v0 | 5827 | 1494 | ~400 |
| k1 | 5415 | 1494 | 401 |
| k2 (rpw 1) | 5170 | 1494 | ~400 |
| k2 (rpw 8, bin_k2) | 5879 | 1494 | 493 (slow state: not comparable) |
| k3 | 5167 | 1362 | 400 |
| k4 | 5630 | 1253 | 493 (slow state: not comparable) |
| k5 | 5267 | 1205 | 409 |
| k6 | 5565 | 1109 | 494 (slow state: not comparable) |

Wall time per token under nsys: ~12.3-13.6 ms in all of them; the difference with the busy time (~7 ms) is the waits of
the expert cache (round trip to the host and PCIe uploads), which the kernels do not touch.

## tok/s alternated against bin_v0

Session 2026-12-11 (3 rounds): v0 77.71 · k3 82.47 (+6.1 %).
Session 2026-12-11 (3 rounds): v0 84.21 · k3 86.73 (+3.0 %) · k4 87.14 (+3.5 %).
Session 2026-12-12: bin_v0 alone at 76.7 tok/s → laptop in ECO mode; only alternated comparisons are valid.

Session 2026-12-12, ECO, 2 rounds in order v0..k6 and then k6..v0 (short oracle 400 tokens × 3 prompts; SM clock 2380-2560 MHz, 79 W):

| Version | Round 1 | Round 2 | Mean | vs v0 | Short oracle of this run |
|---|---|---|---|---|---|
| v0 | 77.62 | 78.17 | 77.90 | — | reference |
| k1 | 80.04 | 80.05 | 80.05 | +2.8 % | — |
| k2 | 80.75 | 80.62 | 80.69 | +3.6 % | — |
| k3 | 84.12 | 81.44 | 82.78 | +6.3 % | — |
| k4 | 85.07 | 82.05 | 83.56 | +7.3 % | — |
| k5 | 84.08 | 81.88 | 82.98 | +6.5 % | — |
| k6* | 81.70 | 82.45 | 82.08 | +5.4 % | IDENTICAL (and long IDENTICAL) |

VRAM: 11 561-11 628 MiB in all of them (the rise to 11 626 happens mid-session and affects v0 equally).
Differences between k3, k4 and k5 (±1 %) are within the noise of 2 rounds.

*k6 = k5 + widened set_rows search window + down·weighted-sum fusion. The profile shows that NEITHER of
the two new fusions activates (there are still 48 set_rows and 48 moe_weighted_reduction per token, 1205 kernels/token):
the identical oracle of k6 does not validate those fusions. Under diagnosis.

Diagnosis (temporary log in the decode graph):
- set_rows: both V and K were being fused, but there was a single slot for "set_rows to skip" and the K fwht
  (which comes after the V one) overwrote it; the V one ran anyway (same value, just redundant). Fixed with
  a list of 4, cleared at the start of each graph.
- down + sum: `ggml_cuda_check_fusion_memory_ranges` always rejected it (dst reuses the memory of an intermediate).
  Replaced with our own check: dst cannot overlap weights, ids or router weights; src1 can, because it is
  quantized earlier into another buffer.

k6 rebuilt: MUL_MAT_ID test OK; short and long oracles IDENTICAL; profile: 0 set_rows and 0 moe_weighted_reduction
per token, 1109 kernels/token (k5: 1205). The profile fell into the slow state (lm_head 494 µs) and cannot be used to
compare times; the fused kernel takes 21.6/17.5 µs (Q6_K/Q4_K) versus 18.9/15.1 + 1.4 for the previous pair in the normal state.

Alternated A/B v0 / k5 / k6 (ECO, 3 rounds):

| Version | R1 | R2 | R3 | Mean | vs v0 |
|---|---|---|---|---|---|
| v0 | 80.08 | 76.59 | 76.74 | 77.80 | — |
| k5 | 84.75 | 84.95 | 85.00 | 84.90 | +9.1 % |
| k6 | 85.93 | 82.84 | 85.95 | 84.91 | +9.1 % |

k6 (set_rows of V and down·sum fusions active) does not improve on k5: saved as bin_k6 / k6.patch, NOT adopted.
Chosen version: k5.

## Validation of k5

- 5 min stress (`tools/estres.py`, 8 varied prompts): 303 s, 53 requests, 15 750 tokens, no hangs
  (slowest request 7.2 s); VRAM 11 537 → max 11 587 → end 11 586 MiB (+49 MiB after the first requests,
  then flat).
- A/B of 156 tasks with the 30B model (`--moe`): v0 154/156 · k5 154/156
. No loss.

## Tree state

`tools/llama_src` is left with the k6 code (k6.patch). To go back to k5:
`git -C tools/llama_src checkout -- ggml` and apply `tools/patches/k5.patch`.
