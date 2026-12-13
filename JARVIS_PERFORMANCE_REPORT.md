# JARVIS OS — MEASURED PERFORMANCE REPORT

All metrics below were directly measured on the active Windows host (Python 3.11.15, Vite 8.2.1). Unverified runtime characteristics (e.g., interactive live WebGL FPS in a physical browser GPU profiler) are explicitly noted as not measured automatically.

## 1. Backend Startup & Memory Footprint

Measured via isolated `collect_inventory_and_perf.py` using SQLite + `psutil`:
- Process RSS before `JarvisBrain` init: **`114.74 MB`**
- Historical baseline: Process RSS after migrations + `JarvisBrain.initialize()` (loading 132 tools across 29 plugins + 25 concrete agents): **`120.43 MB`** (+**5.69 MB** resident overhead). Re-run required after the specialist expansion.
- Full `run_migrations()` + `JarvisBrain.initialize()` cold boot: **`789.69 ms`** (`JarvisBrain.ready` internal init alone: **`123.9–279.6 ms`** across repeated runs)
- Concurrent ASGI HTTP latency for 2 live diagnostic calls (`/api/desktop/status` + `/api/observability/system`): **`178.64 ms`** total

## 2. Native Win32 Desktop Engine Throughput

Measured against compiled x64 `jarvis_desktop.dll`:
- Window enumeration (`jarvis_enumerate_windows`): **`0.61 ms`** (sandboxed) / **`2.86 ms`** (unsandboxed user desktop, 4 top-level windows, 1 active monitor)
- Lossless GDI + PNG screen region capture (`320x180`, `25,076` bytes): **`23.21 ms`**
- `TypingScheduler` async character-by-character queue (`100` characters, `turbo` target): **`3,122.09 ms`** total elapsed (**`384.4 WPM`** actual sustained throughput using 5-char word convention)
- Live Notepad Win32 integration test (`54` UTF-16 chars incl. `—`, `αβγ`, `\n` + process launch/teardown): **`8.94 s`** total test wall time (3/3 tests in `tests/test_native_desktop_engine.py`)

## 3. Frontend Production Bundle Metrics

Measured from `jarvis/frontend` Vite production build (`7.90 s` total build time):
- Core entry JS (`dist/assets/index-*.js`): **`359.02 kB`** (`112.95 kB` gzip) — down from `1,551 kB` baseline
- Stylesheet (`dist/assets/index-*.css`): **`102.51 kB`** (`16.91 kB` gzip)
- Lazy 3D AI Core chunk (`dist/assets/LivingCoreViewport-*.js`): **`213.40 kB`** (`64.86 kB` gzip)
- Lazy Workflow builder chunk (`dist/assets/WorkflowsPage-*.js`): **`246.37 kB`** (`82.86 kB` gzip)
- Lazy AppShell chunk (`dist/assets/AppShell-*.js`): **`938.72 kB`** (`253.43 kB` gzip)

## 4. Measurements Not Executed

- Live browser 60 FPS GPU frame-time profiling on Intel Core Ultra 7 integrated graphics was not captured automatically because no live headless Chrome DevTools FPS trace was run against the running full-stack server; GPU load-reduction safeguards (adaptive particle scaling, capped DPR, viewport suspension, low-power toggle, and 2D fallback) are implemented and compiled.
