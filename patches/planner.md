# Expert cache planning on the GPU: results per version

Source: `tools/llama_src` = b13145 + `tools/patches/k5.patch` + gN. Binaries in `tools/llama_build/bin_gN`, diffs in
`tools/patches/gN.patch` (includes k5). The tree with k6 that was there before was saved to `tools/patches/k6_arbol_previo.patch`
(k6.patch + test-backend-ops changes).

## Design (g1)

Before: each of the 36 layers with experts on the host is its own split. The scheduler copies the slot map (a host
weight) with a callback that reads the ids (`synchronize`), plans on the CPU (ClassLRU) and queues the uploads by DMA.
The GPU stops at every layer.

g1: all the cache state lives in VRAM (one I32 tensor per group):
`slot_maps[layer][expert]`, `key_of[slot]`, `slot_class[slot]`, `crf[key]`, `last_use[key]`, `clock[layer]`, the miss
list and counters. The slot map of each layer is a view of that tensor, so the lookup `get_rows` no longer reads a
host weight: there is no split, no callback, no synchronization, and the whole decode is captured as a CUDA graph.

The CUDA backend recognizes that `get_rows` (registration by the data pointer of the map, `ggml_backend_cuda_moe_cache_register`
by proc address) and launches instead:

1. `k_moe_cache_plan` (1 block, 1024 threads): distinct experts, updates CRF and class of the hits, and for each miss
   picks a victim with a reduction within the block: an empty slot, or the one with the largest age·2^(7−class) not used
   by this layer. It is the same policy as the CPU `moe_cache_lru` (victim = maximum of age/2^class), with ties broken
   by slot index. It writes the output slots and the (expert, slot) miss list.
2. `k_moe_cache_copy` (64 blocks × 256 threads, `LLAMA_MOE_CACHE_COPY_BLOCKS`): copies the misses by reading pinned
   host memory directly (zero-copy), with all the bytes of all the misses in a single index space and 4 reads in flight
   per thread. With no misses it exits right away.
3. Only with `LLAMA_MOE_CACHE_CHECK=1|2`: `k_moe_cache_check` checks that each used slot has the key of the requested
   expert, that the layer map and `key_of` match, and compares the slot bytes with those on the host (1: three 1 KiB
   windows per tensor; 2: everything). The first error is published in pinned memory; the host checks it before each
   graph and aborts with layer, expert, slot and kind. An out-of-range id or the lack of a victim always abort (`__trap`).

The output does not depend on the policy: the matmul reads the same expert bytes whatever slot they come from.

Disabling and limits: `LLAMA_MOE_CACHE_GPU=0` goes back to the host path. It also goes back if there are misses on the
CPU (`cpu_share > 0`), direct I/O, trace, expert scales, or if the experts are not in pinned memory that the GPU can
read (`cudaPointerGetAttributes`). Batches of more than 32 tokens do not use the cache (as before); their `copy_experts`
fetches the maps from VRAM once per graph.

## Versions

| Version | Change | Short oracle | Long oracle | tok/s vs k5 (alternated) |
|---|---|---|---|---|
| g1 | planning and miss copy on the GPU, no splits | IDENTICAL (6 runs) | IDENTICAL | 102.7 versus 82.7 (+24 %) |

## g1 measurements (session 2026-12-12)

Alternated, short oracle (3 prompts × 400 tokens), `--moe-cache-mib 5000`, laptop in ECO (bin_v0 at 75.4 and 81.6):

| Order | v0 | k5 | g1 | k5 | g1 | v0 |
|---|---|---|---|---|---|---|
| tok/s | 75.41 | 80.41 | 101.65 | 85.07 | 103.80 | 81.63 |

All 6 runs give text IDENTICAL to v0. The later measurements of the session came out higher (g1 ~107 tok/s): the
laptop state changed; only comparisons within each table are valid.

- Splits of the decode graph: 2 (input and GPU); before, 1 + 36 layers with their synchronization.
- nsys profile (graph trace): per token, 8 graph launches (chunks of 512 nodes) ~8 µs apart, with no
  synchronizations within the token. The remaining gap is between tokens (sampling and server on the CPU).
- nsys per-node profile: `k_moe_cache_copy` 2.15 ms/token (36 launches, ~105 MB of misses: ~49 GB/s, the measured
  PCIe ceiling); `k_moe_cache_plan` 6.6 µs per layer, 0.24 ms/token; 1211 kernels/token (k5: 1205).
- Hits (`LLAMA_MOE_CACHE_STATS`): 87.5-87.8 %, the same as the CPU policy (~88 %).
- Blocks of the copy kernel, one run each: 32 → 107.98 and 108.04; 64 → 107.35; 128 → 107.14; 256 → 107.39 tok/s.
  No difference: stays at 64.
- `LLAMA_MOE_CACHE_CHECK=2` (every byte of each used expert): no errors in 1200 tokens, oracle IDENTICAL
  (35 tok/s because of the comparison). With `LLAMA_MOE_CACHE_FAULT=1` (does not copy the misses) and CHECK=1 it aborts
  during warm-up: `MoE cache: GPU check failed: layer 6, expert 119, slot 11, kind 7 (expected 1, found 0)`: the check
  detects slots with bytes that are not those of the expert.
- 5 min stress: 302 s, 61 requests, 18 200 tokens, slowest request 6.1 s, no hangs; VRAM 11 447 → max 11 517 →
  end 11 517 MiB.
- A/B of 156 tasks with `--moe` (log: blob sha256-1194192cf2a1): g1 154/156. The A/B with 4
  workers is not deterministic across binaries of different speed; what shows that the output does not change are
  the oracles.
- `--moe-cache-mib 5300` versus 5000 with g1, alternated: 5000 → 107.97 / 106.94; 5300 → 109.20 / 109.16 (+1.6 %);
  oracle IDENTICAL; VRAM 11 737-11 801 MiB (5000: ~11 510). The planner's own state takes ~64 KB.

## What was not tried or did not work

- Prefetching the next layer from the GPU: not attempted (with the CPU it gave ≤1 % and a concurrent copy kernel
  slows down the computation).
- Batches of 2-32 tokens (short prompts, speculation) use the GPU planner, but only the long oracle covers them.
- Multiple GPUs: the code registers per device, untested.
- No per-node profile of k5 in this session: the figure of 1205 kernels/token is from kernels_resultados.md.

## State

`tools/llama_src` is at b13145 + k5 + g1 (`tools/patches/g1.patch`, includes k5 and the new files
`ggml/src/ggml-cuda/moe-cache.cu/.cuh`). Binary: `tools/llama_build/bin_g1/llama-server.exe`.
