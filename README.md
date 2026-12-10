# Next Generation Model

Agente de programación local: un modelo coder pequeño (7B Q4) o un MoE de 30B (Qwen3-Coder 30B-A3B Q4) servido con
llama.cpp, más herramientas alrededor: documentación oficial indexada (FTS5), ejecución real del código, bucle de
reparación con el error del compilador y verificadores por lenguaje (Python, JavaScript, Rust, C#, GDScript y HTML).

No entrena ni recorta ningún modelo: la mejora viene del arnés. Todo corre en local; solo usa la biblioteca estándar de Python.

## Resultados medidos

Máquina: portátil con RTX 5070 Ti de 12 GB de VRAM y 32 GB de RAM, Windows 11. Detalle y método en `docs/ESTADO.md`;
datos en `docs/*.json`.

| | Resultado |
|---|---|
| 7B pelado, 156 tareas con tests ocultos (5 lenguajes) | 123/156 |
| 7B con arnés (tarjetas de sintaxis, error real, pistas de docs, reglas) | 144/156 |
| MoE 30B-A3B con el mismo arnés | 156/156 |
| Velocidad 7B con drafter 0,5B | ~147 tok/s |
| Velocidad MoE 30B con caché de expertos en GPU | ~93 tok/s (37 antes de afinar) |

Cifras de una sola máquina y una sola pasada por configuración (ruido ~±5 %). Los números de modo eco están en `docs/ESTADO.md`.

## Requisitos

- Python 3.12.
- llama.cpp (build b13145 con CUDA) en `tools/llama/`. No se incluye.
- Los modelos GGUF se leen de los blobs de Ollama: `ollama pull qwen2.5-coder:7b`, `qwen2.5-coder:0.5b` y `qwen3-coder:30b`.
- Para evaluar cada lenguaje: Node, Rust, .NET, Godot 4.7 (.NET) y Chrome, según lo que uses.
- Variables de entorno opcionales: `NGM_GODOT` (ejecutable de consola de Godot), `NGM_GODOT_DIR` (carpeta de Godot .NET con `GodotSharp/`), `NGM_CHROME`.

No se ha probado la instalación desde cero en otra máquina.

## Uso

Siempre `python -I` y desde la raíz del repositorio.

```
python -I scripts/serve.py [--moe]                    # servidor en el puerto 8089
python -I scripts/agent.py "tarea" --lang python      # agente (necesita el servidor)
python -I scripts/docs_index.py --all --reset         # genera data/docs.sqlite (~145 MB)
python -I scripts/validate_harness.py                 # valida el arnés de los 5 lenguajes
python -I scripts/run_ab.py --cond base|full --workers 4 --set dev|holdout|holdout2|all --out docs/x.json
python -I scripts/ab_report.py docs/ab_base_all.json docs/ab_full_rules.json
python -I scripts/bench_tune.py [grupo]               # barridos de rendimiento de llama-server
python -I scripts/docs_mcp.py                         # servidor MCP de documentación
python -I scripts/mcp_server.py                       # servidor MCP que delega tareas al modelo local
```

## Aviso sobre las evaluaciones

Las 156 tareas y sus tests ocultos están en `scripts/langs.py`. Al ser públicas pueden acabar en datos de entrenamiento
de otros modelos, lo que inflaría resultados futuros. El conjunto `holdout` ya se usó para ajustar y no sirve para
afirmar mejoras; solo `holdout2` se mantuvo sin tocar.

## Estado

`docs/ESTADO.md` es la fuente de decisiones, mediciones y pendientes.

## Licencia

MIT, ver `LICENSE`.
