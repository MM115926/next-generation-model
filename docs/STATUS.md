# Next Generation Model: status and decisions

Last update: 2026-12-10. Single source of truth for the project status.

Note: unless stated otherwise, the measurements in this file were taken with the prompts, syntax cards and task statements in Spanish; the raw data of those runs is not published.
Re-run in English (156 tasks, `docs/ab_en_*.json`): bare 7B 123, 7B with harness 142, 30B official binary 153, 30B patched binary 151.
Gatekeeper (`scripts/gatekeeper.py`) with the real model: first reply 19-20 s including load; 116 tok/s at 16384 context, 102 at 32768; VRAM freed when idle.

## Decisions
- No training from scratch and no pruning knowledge out of a model: an already trained base (Qwen2.5-Coder 7B Q4) + drafter + tools. Fine-tuning only if the baseline justifies it (not needed yet).
- Speed: llama.cpp (b13145, CUDA 13.5) with speculative decoding; Ollama does not support it.
- Documentation: local FTS5 index over OFFICIAL sources (Godot 4.7, GodotSharp, .NET, Rust std, Node, Python stdlib). Do not rewrite the docs with an LLM: risk of inventing APIs. A large model is acceptable for hold-out tests and tuning data verified by execution.
- The 7B does not ask for documentation on its own (0 searches in 50 tasks): the lookup is automatic, driven by the compiler error (`scripts/grounding.py`).
- Always evaluate with a hold-out: what was used for tuning (dev) cannot support an improvement claim.

## Measurements
Hardware: RTX 5070 Ti Laptop 12 GB, power limit 140 W (not configurable from nvidia-smi).

Speed (llama-server, 3 code prompts, temperature 0):

| Configuration | mean tok/s | min | mean W |
|---|---|---|---|
| 7B Q4 without drafter | 76 (final repeat: 74) | 76 | 72 |
| + 0.5B drafter, n-max 16, p-min 0.5 (chosen) | 114 (final repeat with an idle machine: 108, min 87) | 96 | 64 |
| + 0.5B drafter, n-max 16, no p-min | 118 | 62 | 71 |
| + 1.5B drafter | 92 | 49 | 71 |
| gemma4:12b on Ollama | 33 | - | 79 |

Quality:
- HumanEval (164 tasks, Python), extractor extended to 120 tasks with an errata filter: 88.4 % in one pass and 88.4 % with repair (`docs/eval_humaneval_v2.json`, 397 s with 4 threads). Repair adds nothing here: the statement already carries the examples the loop would check; the failures are hidden edge cases.
- Multi-language A/B test (`scripts/ab_eval.py`, run with `scripts/run_ab.py`): bare model (base) against drafter + repair with the real error + hints from the official docs + increasing temperature (full). See `docs/ab_*.json` and `scripts/ab_report.py`.
  - Without syntax cards (v3): dev 38/50 → 44/50; hold-out 46/60 → 51/60; total 84/110 (76 %) → 95/110 (86 %); 12 won, 1 lost, p(sign)=0.003.
  - Final version (cards + error→advice rules, 156 tasks): base 123/156 (79 %) → full 144/156 (92 %); 21 won, 0 lost.
    - dev 38/50 → 44/50; holdout 46/60 → 55/60 (contaminated: its failures inspired the cards); fresh holdout2 39/46 → 45/46.
    - By language (base → full): python 25→25/26, javascript 25→25/26, rust 21→24/26, csharp 30→36/39, gdscript 22→34/39.
    - Remaining failures: semantic edge cases not covered by the visible examples (`caesar` in 4 languages) and the occasional GDScript compile error.
  - Execution-based voting among candidates (`--mbr`): 145/156 versus 144/156, with twice the time (1168 s versus 562 s) and 4 times the tokens. Not worth it; left disabled.
  - Time for the full round of 156 tasks: ~560 s with 4 threads (the LLM is serialized with `-np 1`; test execution overlaps).

- Context: `serve.py` went from 8192 to 20480 tokens (KV f16, ~57 KB/token). Measured (`ctx20k-f16`): VRAM 7.5 GB after loading, 104 tok/s on short prompts, and with a 14 361-token prompt it recovers a fact from the beginning (prefill 2454 tok/s, generation 62 tok/s). The model was trained with 32K, so 20K is within its range.

- Large MoE model (Qwen3-Coder 30B-A3B Q4, 18 GB, `serve.py --moe`): experts of the first 24 layers in RAM (`--n-cpu-moe 24`), the rest on the GPU. Speed measured without drafter: 37.3 tok/s (all in RAM: 18.7; 30 layers: 30.9; 18 layers: 9.6 because VRAM overflows, which stays at 11.5 GB used with 24). Quality with the same mechanics (156 tasks, 633 s versus 562 s for the 7B): **155/156 (99.4 %) versus 144/156 (92.3 %) for the 7B**; 11 won, 0 lost, p≈0.001. Python/JS/Rust 26/26, C# 38/39, GDScript 39/39. On the fresh set 46/46 versus 45/46 (ceiling). Limits: 8192 context (VRAM allows no more), ~16 GB of RAM taken, 3 times slower when generating free text.
  - Extensa (an external engine) was not used: it only loads Qwen4 in safetensors and does not support GGUF. The technique taken from it is MoE experts in RAM, which llama.cpp already ships.

- HTML (`agent.py --lang html`, verifier `scripts/htmlcheck.py`, test `scripts/html_compare.py` + `html_agent_eval.py`): a to-do list page with 11 exact requirements and a later 4-point change, loaded in headless Chrome. The scoring tests (27 + 30 behaviour checks) are not seen by the agent. Result (v1 / v2): bare 7B 18/27 · 19/30; bare MoE 26/27 · 29/30; **7B + agent 27/27 · 30/30** (4 attempts for v1, 1 for v2, 63 s in total); MoE + agent 27/27 · 30/30 (1 attempt each, 84 s). With a verifier that only checked that the elements existed, the 7B did worse (16/27): HTML verification must check effects (click, Enter, checkbox, an element "that updates on every change"). Important limit: a single task, and the verifier was refined by looking at its failures; it still needs confirmation with a different page before treating it as general.

- Snake game in HTML (`scripts/snake_eval.py`, `snake_loop.py`; 31 and 38 external behaviour checks, not seen by the agent): MoE 29/31 and 34/38 on the first attempt, 7B 17/31 and 19/38. The agent's generic verifier improved neither (the failures are logic ones: the MoE ignores R after losing; the 7B does not start with the first arrow and turns 180°). With the independent-verifier loop (return only the failures, max. 3 rounds): MoE 31/31 in 1 round and 38/38 in 3; 7B unchanged (17/31 and 15/38). The property tests (`props_core.*`), written without seeing the code, found the MoE's R bug and 16 broken rules in the 7B.
- Tuned MoE (`scripts/bench_tune.py`, `docs/bench_moe_tune.json`, 110+ configurations, idle machine, performance mode): from 37-50 to **~93 tok/s** (without drafter). What gave the improvement: expert cache on the GPU (`--moe-cache-mib 5000` with `--n-cpu-moe 36`, 2 times), loading without mmap (`-lm none`, +35 % over mmap) and `-t 8`. No effect (±3 %): threads 6-16, `-tb`, `-ub`, P-core affinity, priority, polling, `-ot` equivalent to `--n-cpu-moe`. Worse: `mlock`, `cpu-share` 0.1-1, `gate/up` on the CPU (47 tok/s). Ceiling ~95-98 (cache 5500, KV q4); from 5800 MiB of cache VRAM overflows (~11 tok/s). With the fast configuration (`serve.py --moe`): A/B 156/156 in 317 s (previously 155/156 in 633 s).
- Drafter with MoE: the 0.5B Qwen2.5-Coder is not compatible (the server starts without speculation; my first "drafter" measurements were the model without a drafter). With Qwen3 0.6B (compatible vocab, acceptance 0.44-0.80) it runs at 17-26 tok/s: worse. **[Probable]** verifying several tokens activates many different experts and defeats the cache; not measured.
- 7B (fits entirely in VRAM): base ~98 tok/s; with the 0.5B drafter ~147 (119-168 depending on the prompt, acceptance 0.6-0.72). `-lm none`, KV q8 and n-gram change nothing (n-gram shows no speculation in the log).
- Laptop eco mode (the Windows plan stayed at "Best performance", so this is the manufacturer's mode), measured with the same configurations, one server at a time and an idle machine (one pass per configuration, noise ~±5 %):

  | Configuration | Performance | Eco | Eco/perf. |
  |---|---|---|---|
  | Old MoE (`--n-cpu-moe 24`) | 49.6 tok/s | 33.6 | 0.68 |
  | New MoE (cache + n36, `serve.py --moe`) | 95.2 | 77.7 | 0.82 |
  | 7B | 98.2 | 75.4 | 0.77 |
  | 7B + 0.5B drafter | 147.3 | 109.2 | 0.74 |

  Prefill drops too (-25 % to -43 %). GPU power: new MoE 84 W to 63 W, 7B 101 W to 69 W. The old MoE is the most affected because it depends on the CPU. Results in `docs/bench_moe_tune.json` (suffix `-eco`). Not measured: temperature or fan noise.
- Not measured: quality with KV q4; Q3/IQ4_XS; ik_llama.cpp; Windows/GPU settings (game mode, HAGS, power limit); the isolated effect of performance mode (the old 37 tok/s were measured earlier, under other conditions).

## Own bugs found (do not repeat)
- The repair feedback showed "no output" instead of the compiler error: compile-error repair did not work (1/9 → 5/9 after fixing it).
- `@GlobalScope` and `@GDScript` were not split by member in the index (regex without `@`).
- The MCP server crashed on non-cp1252 characters (emoji in the Godot docs).
- Differences of 1-3 tasks between runs are noise (a different prompt, not a mechanism).
- The first tok/s measurements inside the evaluation (30-40) were contaminated by a busy CPU; the valid measurement is `bench_llama.py` with an idle machine.
- `delegate_code` used an old SEARCH protocol without hints or cards: the 7B model never searches on its own, retrieval must be automatic.

## MCP client
`delegate_code` uses the same mechanics as the evaluation (`agent.py`: syntax card, real error + doc hints + `cards.RULES`, increasing temperature, repeated-code detection). Test: GDScript `wrap_angle_deg` went from UNVERIFIED (5 steps) to VERIFIED (2 steps).
MCP server `local-coder` registered at user level (removed with the client's command for removing MCP servers, user scope). Tools: `delegate_code`, `ask_local`, `search_docs`, `read_doc`, `local_model_status`, `stop_local_model`. Starts the model on demand and unloads it after 10 min of inactivity. Visible in new sessions.

## Open items
- Try `delegate_code` from a new MCP client session (in the MCP server it already verifies Rust and GDScript end to end).
- Light fine-tuning only if systematic failures remain that neither docs nor cards fix (data verified by execution, possibly produced by a large model).
- Known limit: GDScript is still the weakest language; the Rust index has no separate members.

## MoE speed: expert cache planner on the GPU (2026-12-12)

`serve --moe` uses the self-built `tools/llama_moe/llama-server.exe` (b13145, CUDA 13.0) with `--spec-type ngram-mod`.
Patch: `tools/patches/g1.patch` (includes the k5 kernels). To go back to the official binary, delete or rename `tools/llama_moe`.

| tok/s with ECO mode off, 2 alternated rounds | generation |
|---|---|
| self-built, unchanged | 100.9 / 98.1 |
| + kernels (k5) | 103.2 / 101.9 |
| + GPU planner (g1) | 132.3 / 131.7 |

- Text at temperature 0 identical to the unchanged build (short and long prompts). It does not match that of the official binary.
- ngram-mod: 107.8 -> 135.7 tok/s when editing code (one round, one prompt), no change when generating new code.
- 156 tasks with g1 + ngram: 154/156.
- 5300 MiB cache: no clear gain; stays at 5000.
- Current limit: the copies of missed experts over PCIe (~2.15 ms/token at ~49 GB/s).
- `tools/llama_src` is at b13145 + k5 + g1.

- Known case: with the balanced-parentheses task, the first reply (chat, temperature 0) of the self-built binary, with and without patches, falls into a `()()` loop up to the 1500-token cap; the official binary does not. In the 156 tasks there was no runaway reply. The agent does not recover because it keeps that reply in the context.

The patch and how to build it are in `patches/` (versioned); `tools/patches` are working copies.
