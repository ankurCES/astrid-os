# Gate G1 — local inference ceiling on sargo

Measured 2026-12-13 on the booted stock Android 12, Pixel 3a (SDM670, 4 GB),
`llama-bench` build ead0e29 cross-compiled with NDK 30 (arm64-v8a, Release,
`GGML_NATIVE=OFF`, OpenMP off), models Qwen2.5-Instruct Q4_K_M, `/data/local/tmp`.

| model | size | threads | pp t/s | tg t/s |
|---|---|---:|---:|---:|
| Qwen2.5-0.5B (630M) | 463 MiB | 2 | 18.6 (p128) | 13.7 |
| | | 4 | 24.8 (p256) | 11.8 |
| | | 6 | 30.7 (p128) | 15.1 |
| | | **8** | **36.6 (p128)** | **17.8** |
| Qwen2.5-1.5B (1.78B) | 1.04 GiB | 4 | 8.6 (p256) | 4.9 |
| | | **8** | **11.6 (p256)** | **5.4** |
| Qwen2.5-3B (3.4B) | 1.95 GiB | 8 | 5.3 (p128) | 3.0 |

Battery temp rose 27.5 °C → 36.5 °C across the run; the 3B numbers are post-soak and
thermally degraded. Thread scaling is monotonic to 8 threads on this SoC for small models
(the A55 cluster pays for itself); the plan's "pin to 2×A75" assumption is wrong.

## Consequence for the plan

- T2 local brain = **1–1.5B Q4**. 0.5B is the interaction sweet spot (17.8 tok/s ⇒ ~55
  words/s, faster than reading speed); 1.5B is usable for short replies (~5.4 tok/s).
- 3B fits in RAM (1.95 GiB) but is 3.0 tok/s: offline-emergency only, never the default.
- Prefill is the real cost: 1.5B at 11.6 tok/s means a 512-token prompt is ~44 s. Context
  must stay ≤1–2K and KV must be cached; tool schemas must be small.
- Thermal: sustained load throttles; measure a 10-minute run before fixing `memory.max`.

## GPU path (G6, partial)

`llama-bench` rebuilt with `GGML_VULKAN=ON` (NDK 30, `-fexceptions`, Vulkan-Hpp 1.4.363)
and run with `-ngl 99`: the device's vendor Vulkan driver reports **"Vulkan 1.2 required"**
— Adreno 615 on Android 12 exposes Vulkan 1.1 only, so llama.cpp's Vulkan backend refuses to
initialise and silently falls back to CPU (pp 8.3 / tg 4.7, i.e. the CPU numbers).

Consequence: GPU offload cannot be validated on stock Android. It must be re-tested on
mainline with **Mesa Turnip (Vulkan 1.3)**, where it may work — but bandwidth-bound decode
will not improve much, so the plan keeps GPU for prefill experiments only and does not
depend on it.
