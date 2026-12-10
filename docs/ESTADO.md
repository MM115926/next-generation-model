# Next Generation Model: estado y decisiones

Última actualización: 2026-12-10. Fuente única de estado del proyecto.

## Decisiones
- No entrenar de cero ni recortar conocimiento de un modelo: base ya entrenada (Qwen2.5-Coder 7B Q4) + drafter + herramientas. Fine-tuning solo si la línea base lo justifica (no hace falta todavía).
- Velocidad: llama.cpp (b13145, CUDA 13.5) con decodificación especulativa; Ollama no la soporta.
- Documentación: índice local FTS5 sobre fuentes OFICIALES (Godot 4.7, GodotSharp, .NET, Rust std, Node, stdlib Python). No reescribir los docs con un LLM: riesgo de inventar API. un modelo grande sí para tests hold-out y datos de ajuste verificados por ejecución.
- El 7B no pide documentación por iniciativa propia (0 búsquedas en 50 tareas): la consulta es automática a partir del error del compilador (`scripts/grounding.py`).
- Evaluar siempre con hold-out: lo usado para ajustar (dev) no sirve para afirmar mejora.

## Mediciones
Hardware: RTX 5070 Ti Laptop 12 GB, límite de potencia 140 W (no configurable desde nvidia-smi).

Velocidad (llama-server, 3 prompts de código, temperatura 0):

| Configuración | tok/s medio | mín | W medio |
|---|---|---|---|
| 7B Q4 sin drafter | 76 (repetición final: 74) | 76 | 72 |
| + drafter 0,5B, n-max 16, p-min 0.5 (elegida) | 114 (repetición final con la máquina quieta: 108, mín 87) | 96 | 64 |
| + drafter 0,5B, n-max 16, sin p-min | 118 | 62 | 71 |
| + drafter 1,5B | 92 | 49 | 71 |
| gemma4:12b en Ollama | 33 | - | 79 |

Calidad:
- HumanEval (164 tareas, Python), extractor ampliado a 120 tareas con filtro de erratas: 88,4 % en una pasada y 88,4 % con reparación (`docs/eval_humaneval_v2.json`, 397 s con 4 hilos). La reparación no aporta aquí: el enunciado ya trae los ejemplos que el bucle comprobaría; los fallos son casos límite ocultos.
- Prueba A/B multilenguaje (`scripts/ab_eval.py`, ejecutada con `scripts/run_ab.py`): modelo pelado (base) contra drafter + reparación con error real + pistas de docs oficiales + temperatura creciente (full). Ver `docs/ab_*.json` y `scripts/ab_report.py`.
  - Sin tarjetas de sintaxis (v3): dev 38/50 → 44/50; hold-out 46/60 → 51/60; total 84/110 (76 %) → 95/110 (86 %); 12 ganadas, 1 perdida, p(signos)=0,003.
  - Versión final (tarjetas + reglas error→consejo, 156 tareas, `docs/ab_full_rules.json`): base 123/156 (79 %) → full 144/156 (92 %); 21 ganadas, 0 perdidas.
    - dev 38/50 → 44/50; holdout 46/60 → 55/60 (contaminado: sus fallos inspiraron las tarjetas); holdout2 fresco 39/46 → 45/46.
    - Por lenguaje (base → full): python 25→25/26, javascript 25→25/26, rust 21→24/26, csharp 30→36/39, gdscript 22→34/39.
    - Fallos restantes: casos límite semánticos no cubiertos por los ejemplos visibles (`caesar` en 4 lenguajes) y algún error de compilación de GDScript.
  - Votación por ejecución entre candidatas (`--mbr`, `docs/ab_full_mbr.json`): 145/156 frente a 144/156, con el doble de tiempo (1168 s frente a 562 s) y 4 veces los tokens. No compensa; queda desactivada.
  - Tiempo de la ronda completa de 156 tareas: ~560 s con 4 hilos (el LLM está serializado con `-np 1`; se solapa la ejecución de pruebas).

- Contexto: `serve.py` pasó de 8192 a 20480 tokens (KV f16, ~57 KB/token). Medido (`ctx20k-f16`): VRAM 7,5 GB tras cargar, 104 tok/s en prompts cortos, y con un prompt de 14 361 tokens recupera un dato del principio (prefill 2454 tok/s, generación 62 tok/s). El modelo se entrenó con 32K, así que 20K está dentro de su rango.

- Modelo grande MoE (Qwen3-Coder 30B-A3B Q4, 18 GB, `serve.py --moe`): expertos de las 24 primeras capas en RAM (`--n-cpu-moe 24`), el resto en GPU. Velocidad medida sin drafter: 37,3 tok/s (todo en RAM: 18,7; 30 capas: 30,9; 18 capas: 9,6 porque desborda la VRAM, que queda en 11,5 GB usados con 24). Calidad con la misma mecánica (`docs/ab_moe_full.json`, 156 tareas, 633 s frente a 562 s del 7B): **155/156 (99,4 %) frente a 144/156 (92,3 %) del 7B**; 11 ganadas, 0 perdidas, p≈0,001. Python/JS/Rust 26/26, C# 38/39, GDScript 39/39. En el conjunto fresco 46/46 frente a 45/46 (techo). Límites: contexto 8192 (la VRAM no deja más), ~16 GB de RAM ocupados, 3 veces más lento al generar texto libre.
  - Extensa (motor externo) no se usó: solo carga Qwen4 en safetensors y no soporta GGUF. La técnica que se aprovechó es la de expertos MoE en RAM, que llama.cpp ya trae.

- HTML (`agent.py --lang html`, verificador `scripts/htmlcheck.py`, prueba `scripts/html_compare.py` + `html_agent_eval.py`): una página de lista de tareas con 11 requisitos exactos y un cambio posterior de 4 puntos, cargada en Chrome sin ventana. Las pruebas de puntuación (27 + 30 comprobaciones de comportamiento) no las ve el agente. Resultado (v1 / v2): 7B pelado 18/27 · 19/30; MoE pelado 26/27 · 29/30; **7B + agente 27/27 · 30/30** (4 intentos la v1, 1 la v2, 63 s en total); MoE + agente 27/27 · 30/30 (1 intento cada una, 84 s). Con un verificador que solo miraba que los elementos existieran, el 7B salió peor (16/27): la verificación de HTML debe comprobar efectos (clic, Enter, casilla, elemento "que se actualiza en cada cambio"). Límite importante: una sola tarea, y el verificador se afinó viendo sus fallos; falta confirmarlo con una página distinta antes de darlo por general.

- Juego de la serpiente en HTML (`scripts/snake_eval.py`, `snake_loop.py`; 31 y 38 comprobaciones de comportamiento externas, sin que el agente las vea): MoE 29/31 y 34/38 en el primer intento, 7B 17/31 y 19/38. El verificador genérico del agente no mejoró ninguno (los fallos son de lógica: el MoE ignora R tras perder; el 7B no arranca con la primera flecha y gira 180°). Con el bucle de la skill `verificador-local` (devolver solo los fallos, máx. 3 rondas): MoE 31/31 en 1 ronda y 38/38 en 3; 7B sin cambios (17/31 y 15/38). Las pruebas de propiedades (`verificador-local`, `props_core.*`) encontraron sin ver el código el bug de R del MoE y 16 reglas rotas del 7B.
- MoE afinado (`scripts/bench_tune.py`, `docs/bench_moe_tune.json`, 110+ configuraciones, máquina quieta, modo rendimiento): de 37-50 a **~93 tok/s** (sin drafter). Lo que dio la mejora: caché de expertos en GPU (`--moe-cache-mib 5000` con `--n-cpu-moe 36`, 2 veces), carga sin mmap (`-lm none`, +35 % frente a mmap) y `-t 8`. Sin efecto (±3 %): hilos 6-16, `-tb`, `-ub`, afinidad a núcleos P, prioridad, polling, `-ot` equivalente a `--n-cpu-moe`. Peor: `mlock`, `cpu-share` 0,1-1, `gate/up` en CPU (47 tok/s). Techo ~95-98 (caché 5500, KV q4); a partir de 5800 MiB de caché la VRAM se desborda (~11 tok/s). Con la config rápida (`serve.py --moe`): A/B 156/156 en 317 s (antes 155/156 en 633 s; `docs/ab_moe_fast.json`).
- Drafter con MoE: el 0,5B de Qwen2.5-Coder no es compatible (el servidor arranca sin especulación; mis primeras medidas de «drafter» eran el modelo sin drafter). Con Qwen3 0,6B (vocab compatible, aceptación 0,44-0,80) va a 17-26 tok/s: peor. **[Probable]** verificar varios tokens activa muchos expertos distintos y anula la caché; no medido.
- 7B (cabe entero en VRAM): base ~98 tok/s; con drafter 0,5B ~147 (119-168 según el prompt, aceptación 0,6-0,72). `-lm none`, KV q8 y n-gram no cambian nada (n-gram no muestra especulación en el log).
- Modo eco del portátil (el plan de Windows seguía en «Máximo rendimiento», así que el modo es el del fabricante), medido con las mismas configuraciones, un servidor a la vez y la máquina quieta (una pasada por configuración, ruido ~±5 %):

  | Configuración | Rendimiento | Eco | Eco/rend. |
  |---|---|---|---|
  | MoE antiguo (`--n-cpu-moe 24`) | 49,6 tok/s | 33,6 | 0,68 |
  | MoE nuevo (caché + n36, `serve.py --moe`) | 95,2 | 77,7 | 0,82 |
  | 7B | 98,2 | 75,4 | 0,77 |
  | 7B + drafter 0,5B | 147,3 | 109,2 | 0,74 |

  El prefill también baja (-25 % a -43 %). Potencia de la GPU: MoE nuevo 84 W a 63 W, 7B 101 W a 69 W. El MoE antiguo es el más afectado porque depende de la CPU. Resultados en `docs/bench_moe_tune.json` (sufijo `-eco`). No medidos: temperatura ni ruido del ventilador.
- No medido: calidad con KV q4; Q3/IQ4_XS; ik_llama.cpp; ajustes de Windows/GPU (modo juego, HAGS, límite de potencia); el efecto aislado del modo rendimiento (las 37 tok/s antiguas se midieron antes, en otras condiciones).

## Bugs propios encontrados (no repetir)
- El feedback de reparación mostraba "sin salida" en vez del error del compilador: la reparación de errores de compilación no funcionaba (1/9 → 5/9 al corregirlo).
- `@GlobalScope` y `@GDScript` no se dividían por miembro en el índice (regex sin `@`).
- El servidor MCP caía con caracteres no cp1252 (emoji de los docs de Godot).
- Las diferencias de 1-3 tareas entre ejecuciones son ruido (prompt distinto, no mecanismo).
- Las primeras medidas de tok/s dentro de la evaluación (30-40) estaban contaminadas por CPU ocupada; la medida válida es `bench_llama.py` con la máquina quieta.
- `delegate_code` usaba un protocolo SEARCH antiguo sin pistas ni tarjetas: el modelo de 7B nunca busca por su cuenta, la recuperación debe ser automática.

## Cliente MCP
`delegate_code` usa la misma mecánica que la evaluación (`agent.py`: tarjeta de sintaxis, error real + pistas de docs + reglas `cards.RULES`, temperatura creciente, detección de código repetido). Prueba: GDScript `wrap_angle_deg` pasó de SIN VERIFICAR (5 pasos) a VERIFICADO (2 pasos).
Servidor MCP `local-coder` registrado a nivel de usuario (se quita con el comando de baja de servidores MCP del cliente, ámbito de usuario). Herramientas: `delegate_code`, `ask_local`, `search_docs`, `read_doc`, `local_model_status`, `stop_local_model`. Arranca el modelo bajo demanda y lo descarga tras 10 min de inactividad. Visible en sesiones nuevas.

## Pendiente
- Probar `delegate_code` desde una sesión nueva del cliente MCP (en el servidor MCP ya verifica Rust y GDScript de extremo a extremo).
- Fine-tuning ligero solo si quedan fallos sistemáticos que ni docs ni tarjetas arreglan (datos verificados por ejecución, posiblemente generados con un modelo grande).
- Límite conocido: GDScript sigue siendo el lenguaje más débil; el índice de Rust no tiene miembros por separado.
