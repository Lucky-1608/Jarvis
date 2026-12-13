# FRONTEND DESIGN SYSTEM — Jarvis OS

## 1. Visual Direction & Philosophy

Jarvis OS combines **precision AI-native software ergonomics** (inspired by VAS.AI's clarity, spacing discipline, and operator-first workflows without sharing code or runtime dependencies) with **Jarvis's cinematic graphite identity** and a **5-layer living 3D AI core**.

Core principles:
- **Near-black machined graphite surfaces** instead of pure `#000000` or washed-out navy.
- **Restrained cyan (`#38d2f4`) and cool-white (`#edf2f8`) lighting** reserved strictly for focus, active state, and live telemetry.
- **Zero fake telemetry, zero decorative card clutter, zero excessive neon or heavy blur.**
- **Contextual grouping:** 30 workspaces organized into 4 clean sidebar groups (`Core`, `Autonomy`, `Workspaces`, `Platform`) with dedicated `subbar` tab strips so headers never overcrowd.

## 2. Design Tokens (`jarvis/frontend/src/index.css`)

| Token | Value | Usage |
| --- | --- | --- |
| `--j-canvas` | `#080a0e` | Primary application canvas background |
| `--j-rail` | `#0d1016` | Sidebar rail, inspector drawer, sub-navigation strip |
| `--j-surface` | `#12161f` | Standard workspace panels and cards |
| `--j-surface-elevated` | `#171c28` | Popovers, dialogs, command palette |
| `--j-interactive` | `#1c2333` | Active nav items, pressed controls, user message surfaces |
| `--j-border` | `rgba(148, 163, 184, 0.14)` | Subtle structural hairlines |
| `--j-border-strong` | `rgba(148, 163, 184, 0.26)` | Focused controls, active badges |
| `--j-ice` | `#edf2f8` | Primary high-contrast foreground text |
| `--j-slate` | `#9aa7bc` | Secondary labels and descriptions |
| `--j-muted` | `#6b778c` | Metadata, timestamps, hints |
| `--j-cyan` | `#38d2f4` | Primary Jarvis illumination and active focus |
| `--j-violet` | `#9b8afb` | Reasoning / thinking / orchestration accent |
| `--j-success` | `#4cc38a` | Verified active / healthy / approved states |
| `--j-warning` | `#e5b567` | Pending human approvals / caution |
| `--j-danger` | `#e56b7a` | Emergency stop / errors / denials |

## 3. Typography

- **UI Sans:** `Inter`, system-ui fallback — tight letter-spacing on headings, clean scannable hierarchy (`12px–14px` workspace density).
- **Brand Display:** `Space Grotesk` for workspace titles and identity mark.
- **Technical Monospace:** `JetBrains Mono` with `tabular-nums` for WPM, cursor coordinates `(X, Y)`, FPS, PIDs, tokens, approval IDs, and logs.

## 4. Shared Primitives (`jarvis/frontend/src/components/ui/WorkspacePrimitives.tsx`)

- `SurfaceCard` / `SurfacePanel` — Consistent bordered graphite containers with optional title, subtitle, and right-aligned action slots.
- `StatusPill` — Semantic status badges (`neutral`, `info`, `success`, `warning`, `danger`, `violet`) with optional live indicator dot.
- `TabBar` — Accessible ARIA `role="tablist"` / `role="tab"` contextual workspace switcher.
- `MetricTile` — Compact tabular metric block without dashboard bloat.
- `ActionButton` — Standardized `primary`, `secondary`, `ghost`, `success`, `danger` controls (`xs`, `sm`, `md`).
- `EmptyState`, `LoadingState`, `ErrorBanner`, `UnavailableState`, `OfflineBanner` — Truthful state communication when data is empty, loading, errored, unsupported on host OS, or disconnected.
- `VirtualList` — Windowed list rendering for long logs and history lists.
- `MarkdownRenderer` (`MarkdownRenderer.tsx`) — Syntax-highlighted code blocks, one-click copy, inline citations, and safe link rendering.

## 5. Signature 5-Layer Living AI Core (`jarvis/frontend/src/components/core/`)

Rendered via React Three Fiber + custom GLSL shaders (`livingCoreShaders.ts`, `JarvisCore3D.tsx`):
1. **Layer 1 — Organic Energy Core:** Volumetric inner plasma nucleus (`AdditiveBlending`) pulsing with `uEnergy`, `uAmplitude`, and `uBass`.
2. **Layer 2 — Translucent Liquid-Glass Shell:** Finite-difference perturbed normals, Fresnel grazing reflections, subtle chromatic R/G/B edge dispersion, and cool-white studio specular highlights driven by simplex FBM + `uBass`/`uMid`.
3. **Layer 3 — Internal Energy Currents:** Counter-rotating ridged-noise neural filaments glowing inside the liquid shell, ordered by `uOrder` and `uMid`.
4. **Layer 4 — Neural Particle Halo:** Dual-shell Fibonacci GPU particle field (`3,000` normal / `1,100` iGPU eco / `700` compact) reactive to `uAmplitude`, `uHigh`, and `uContraction`.
5. **Layer 5 — Atmospheric Illumination:** `BackSide` volumetric corona paired with restrained `Bloom` postprocessing (disabled in `lowPowerMode` and `compact` mode).

### Viewport Modes & Hardware Safety
- **Modes:** `command` (Command Center with live measured FPS pill), `voice` (Immersive Voice Mode reactive to live mic & TTS 3-band Web Audio FFT), `compact` (Context-Aware Inspector across all workspaces).
- **15 Backend-Driven States (`coreStates.ts`):** `idle`, `listening`, `transcribing`, `thinking`, `planning`, `researching`, `coding`, `executing`, `desktop_typing`, `speaking`, `awaiting_approval`, `paused`, `success`, `error`, `offline`.
- **iGPU / 16 GB RAM Safeguards:** Lazy-loaded Three.js chunk (`LivingCoreCanvas.tsx`), DPR capped at `1.5` (`1.0` in eco/compact), explicit `.dispose()` on all 5 geometries and materials, `frameloop="never"` on hidden tabs, and automatic `WebGLFallbackBlob` when WebGL fails or `prefers-reduced-motion` is enabled.

## 6. Global Shell & Keyboard Shortcuts (`AppShell.tsx`)

| Shortcut | Action |
| --- | --- |
| `Ctrl+K` / `Cmd+K` | Open Global Command Palette & Search |
| `Ctrl+B` | Toggle collapsible navigation sidebar |
| `Ctrl+I` | Toggle Context-Aware Inspector (includes compact 3D AI core) |
| `Ctrl+Shift+E` | Trigger Global Emergency Stop |
| `?` | Open Keyboard Shortcuts Reference modal |
| `Escape` | Close active dialog / palette / popover |
