# Next Generation Model

A local coding agent: a small coder model (7B Q4) or a 30B mixture-of-experts model (Qwen3-Coder 30B-A3B Q4) served
with llama.cpp, wrapped in tooling: indexed official documentation (SQLite FTS5), real code execution, a repair loop
that feeds the compiler's error back to the model, and per-language verifiers (Python, JavaScript, Rust, C#,
GDScript and HTML).

It does not train or prune any model: the gains come from the harness. Everything runs locally and the code uses only
the Python standard library.

## Measured results

Machine: laptop with an RTX 5070 Ti (12 GB VRAM) and 32 GB RAM, Windows 11. Details and methodology are in
`docs/STATUS.md`; raw data is in `docs/*.json`.

| | Result |
|---|---|
| Bare 7B, 156 tasks with hidden tests (5 languages) | 123/156 |
| 7B with the harness (syntax cards, real error, doc hints, rules) | 142/156 |
| 30B-A3B MoE with the same harness, official llama.cpp | 153/156 |
| 30B-A3B MoE with the same harness, patched llama.cpp | 151/156 |
| 7B speed with a 0.5B draft model | ~147 tok/s |
| 30B MoE speed with a GPU expert cache, official llama.cpp | ~93 tok/s (37 before tuning) |
| 30B MoE speed with the patch in `patches/` | ~132 tok/s (~100 for the unpatched build of the same toolchain) |

Task results were measured with English prompts and tasks (`docs/ab_en_*.json`). An earlier run with the same tasks
written in Spanish gave 156/156 for the MoE and 144/156 for the 7B harness, so the prompt language matters and
differences of a few tasks are within run-to-run variation. Through the gatekeeper the patched MoE answered at about
116 tok/s with a 16384-token context and 102 tok/s with 32768 (two short requests each).

A later check with other prompts, two alternated rounds of 1500 tokens each, gave 95 tok/s with the official binary,
97 with the unpatched own build and 129 with the patched one.

Figures come from a single machine and a single pass per configuration (noise around ±5 %). Eco-mode numbers are in
`docs/STATUS.md`.

## Speed patch: which models it helps

`patches/` holds a llama.cpp patch that moves the MoE expert cache bookkeeping onto the GPU and speeds up some CUDA
kernels. It is **not** a speed-up for any model. It has only been tested with Qwen3-Coder-30B-A3B on an RTX 5070 Ti
Laptop; the table below comes from reading the code.

| Improvement | Which models benefit |
|---|---|
| GPU-side expert cache (the large gain) | Only MoE models that do not fit in VRAM, of architectures supported by llama.cpp's expert cache |
| CUDA kernels | Quantized models on RTX 50 (Blackwell). Gain varies; other GPUs see little or no change |
| `ngram-mod` speculation (stock llama.cpp) | Any model, but only when it copies or edits text already in the context |

The GPU-side cache needs `--moe-cache-mib` and `-lm none`, no `--moe-cache-cpu-share`, and a format without per-expert
scales. Otherwise it falls back to the original path. Dense models that fit in VRAM get nothing from it.

Output is identical to the unpatched build of the same toolchain, not to the official binary. One known case: for a
balanced-parentheses task, the first greedy reply of the self-built binary (patched or not) loops until the token
limit, while the official binary does not. Build steps are in `patches/README.md`.

## Requirements

- Python 3.12.
- llama.cpp (build b13145 with CUDA) in `tools/llama/`. Not included.
- Optional: the patched `llama-server` in `tools/llama_moe/` (build steps in `patches/README.md`). `serve.py --moe`
  uses it when present and the official one otherwise.
- GGUF models are read from Ollama's blobs: `ollama pull qwen2.5-coder:7b`, `qwen2.5-coder:0.5b` and `qwen3-coder:30b`.
- To evaluate each language you need Node, Rust, the .NET 9 SDK, Godot 4.7 (.NET) and Chrome, depending on what you use.
  C# needs no Godot install: the first run downloads the `GodotSharp` package from NuGet.
- Optional environment variables: `NGM_GODOT` (Godot console executable), `NGM_GODOT_DIR` (Godot .NET folder that
  contains `GodotSharp/`), `NGM_CHROME`.

A fresh clone was checked with `validate_harness.py` on the same machine; a from-scratch install on another machine
has not been tested.

## Usage

Always run `python -I` from the repository root.

```
python -I scripts/serve.py [--moe] [--ctx=N]          # server on port 8089
python -I scripts/gatekeeper.py [--moe]               # on-demand server for apps, port 8088
python -I scripts/agent.py "task" --lang python       # agent (needs the server)
python -I scripts/docs_index.py --all --reset         # builds data/docs.sqlite (~145 MB)
python -I scripts/validate_harness.py                 # validates the harness for the 5 languages
python -I scripts/run_ab.py --cond base|full --workers 4 --set dev|holdout|holdout2|all --out docs/x.json
python -I scripts/ab_report.py docs/ab_en_7b_base.json docs/ab_en_7b_full.json
python -I scripts/bench_tune.py [group]               # llama-server performance sweeps
python -I scripts/docs_mcp.py                         # documentation MCP server
python -I scripts/mcp_server.py                       # MCP server that delegates tasks to the local model
```

## Using it from apps

Any app that accepts an OpenAI-compatible server can use the model.

1. Start the gatekeeper. It loads nothing until the first request arrives and unloads the model after 10 minutes
   without use (`--idle=seconds` changes that):
   ```
   python -I scripts/gatekeeper.py --moe --ctx=16384
   ```
2. In the app, add an "OpenAI compatible" provider:

| Field | Value |
|---|---|
| Base URL | `http://localhost:8088/v1` |
| API key | any text, for example `local` |
| Model | any name; the server uses the one it has loaded |

This is the kind of setting found in Jan (model providers), Continue and Cline (VS Code) and Open WebUI
(connections). None of those apps was tested, and neither was tool calling. The first request after a pause waits for
the model to load. One request is served at a time, only from the same computer. Do not run it at the same time as
`agent.py`: two models would compete for the GPU.

On Windows it can run without a window at login: create a shortcut in the Startup folder (`shell:startup`) with target
`pythonw.exe -I <repo>\scripts\gatekeeper.py --moe --ctx=16384`.

### Context size

`--ctx=N` (or the `NGM_CTX` environment variable) sets the context. The defaults are 8192 tokens for the MoE and
20480 for the 7B. With the MoE, the conversation memory takes VRAM away from the expert cache, so a larger context is
slower; above about 80000 tokens `serve.py` refuses to start on a 12 GB card. Coding apps with long instructions need
a large context. The size set on the server is the one that counts, not the one typed in the app.

## Note on the evaluation sets

The 156 tasks and their hidden tests live in `scripts/langs.py`. Being public, they may end up in other models'
training data, which would inflate future results. The `holdout` set was already used for tuning and cannot support
improvement claims; only `holdout2` was kept untouched.

## Status

`docs/STATUS.md` is the source of truth for decisions, measurements and open items.

## License

MIT, see `LICENSE`.
