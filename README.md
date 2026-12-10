# Next Generation Model

A local coding agent: a small coder model (7B Q4) or a 30B mixture-of-experts model (Qwen3-Coder 30B-A3B Q4) served
with llama.cpp, wrapped in tooling: indexed official documentation (SQLite FTS5), real code execution, a repair loop
that feeds the compiler's error back to the model, and per-language verifiers (Python, JavaScript, Rust, C#,
GDScript and HTML).

It does not train or prune any model: the gains come from the harness. Everything runs locally and the code uses only
the Python standard library.

> The prompts, task descriptions and project notes (`docs/ESTADO.md`) are written in Spanish.

## Measured results

Machine: laptop with an RTX 5070 Ti (12 GB VRAM) and 32 GB RAM, Windows 11. Details and methodology are in
`docs/ESTADO.md`; raw data is in `docs/*.json`.

| | Result |
|---|---|
| Bare 7B, 156 tasks with hidden tests (5 languages) | 123/156 |
| 7B with the harness (syntax cards, real error, doc hints, rules) | 144/156 |
| 30B-A3B MoE with the same harness | 156/156 |
| 7B speed with a 0.5B draft model | ~147 tok/s |
| 30B MoE speed with a GPU expert cache | ~93 tok/s (37 before tuning) |

Figures come from a single machine and a single pass per configuration (noise around ±5 %). Eco-mode numbers are in
`docs/ESTADO.md`.

## Requirements

- Python 3.12.
- llama.cpp (build b13145 with CUDA) in `tools/llama/`. Not included.
- GGUF models are read from Ollama's blobs: `ollama pull qwen2.5-coder:7b`, `qwen2.5-coder:0.5b` and `qwen3-coder:30b`.
- To evaluate each language you need Node, Rust, .NET, Godot 4.7 (.NET) and Chrome, depending on what you use.
- Optional environment variables: `NGM_GODOT` (Godot console executable), `NGM_GODOT_DIR` (Godot .NET folder that
  contains `GodotSharp/`), `NGM_CHROME`.

A from-scratch install on another machine has not been tested.

## Usage

Always run `python -I` from the repository root.

```
python -I scripts/serve.py [--moe]                    # server on port 8089
python -I scripts/agent.py "task" --lang python       # agent (needs the server)
python -I scripts/docs_index.py --all --reset         # builds data/docs.sqlite (~145 MB)
python -I scripts/validate_harness.py                 # validates the harness for the 5 languages
python -I scripts/run_ab.py --cond base|full --workers 4 --set dev|holdout|holdout2|all --out docs/x.json
python -I scripts/ab_report.py docs/ab_base_all.json docs/ab_full_rules.json
python -I scripts/bench_tune.py [group]               # llama-server performance sweeps
python -I scripts/docs_mcp.py                         # documentation MCP server
python -I scripts/mcp_server.py                       # MCP server that delegates tasks to the local model
```

## Note on the evaluation sets

The 156 tasks and their hidden tests live in `scripts/langs.py`. Being public, they may end up in other models'
training data, which would inflate future results. The `holdout` set was already used for tuning and cannot support
improvement claims; only `holdout2` was kept untouched.

## Status

`docs/ESTADO.md` is the source of truth for decisions, measurements and open items.

## License

MIT, see `LICENSE`.
