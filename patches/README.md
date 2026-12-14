# llama.cpp patch: GPU-side MoE expert cache and faster CUDA kernels

Base: llama.cpp tag `b13145` (commit `efa8709`), MIT license. Tested only with Qwen3-Coder-30B-A3B Q4 on an
RTX 5070 Ti Laptop 12 GB, Windows 11, CUDA 13.0, MSVC 14.44.

## Build

From a Visual Studio x64 developer prompt, with CUDA, CMake and Ninja on PATH:

```
git clone --depth 1 --branch b13145 https://github.com/ggml-org/llama.cpp llama_src
git -C llama_src apply <repo>/patches/llama.cpp-b13145-moe-gpu.patch
cmake -S llama_src -B llama_build -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120 -DBUILD_SHARED_LIBS=OFF -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DGGML_NATIVE=ON
cmake --build llama_build --target llama-server -j 12
```

Copy `llama_build/bin/llama-server.exe` to `tools/llama_moe/`. `scripts/serve.py --moe` picks it up.

## Results

Generation speed, two alternated rounds: 100.9/98.1 tok/s unpatched, 132.3/131.7 tok/s patched. Output at
temperature 0 is identical to the unpatched build of the same toolchain. It is not identical to the official
prebuilt binary. Details: `planner.md` and `kernels.md`.
