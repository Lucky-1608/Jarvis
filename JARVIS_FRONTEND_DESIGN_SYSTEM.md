# JARVIS OS — FRONTEND DESIGN SYSTEM & ARCHITECTURE

## 1. Visual Language & Graphite Spatial Tokens (`jarvis/frontend/src/index.css`)

- **Palette & Surfaces**: Inspired by `VAS.AI`'s calm obsidian engineering restraint while maintaining a distinct Jarvis OS identity: machined near-black graphite (`--j-canvas: #080a0e`, `--j-rail: #0d1016`, `--j-surface: #12161f`, `--j-surface-elevated: #161b26`, `--j-interactive: #1b212e`), hairline borders (`#222835` / `#31394b`), cool-white primary ink (`#edf2f8`), slate secondary ink (`#97a3b6`), and restrained cyan illumination (`#38d2f4`) paired with AA-accessible semantic accents (`#4cc38a` success, `#e5b567` approval/warning, `#e56b7a` danger/E-stop).
- **Typography**: `Space Grotesk` for architectural titles, `Inter` (`cv02`, `cv03`, `cv04`, `cv11`) for UI & prose (capped at `76ch` in Markdown), and `JetBrains Mono` with `tabular-nums` for telemetry, WPM, code blocks, and trace IDs.
- **Application Shell (`src/components/layout/AppShell.tsx`)**:
  - Collapsible left rail (`Ctrl+B`) with 4 collapsible groups (`Core`, `Autonomy`, `Workspaces`, `Platform`), `+ New conversation`, and Operator account popover.
  - Slim top architectural header + dedicated `subbar` tab strip preventing title crowding on multi-tab workspaces.
  - Keyboard-navigable Command Palette & Global Search (`Ctrl+K`, `↑`/`↓`/`Enter`, deep search via `POST /api/research/search-all`), Notification Center popover, Quick Approval Center popover (inline Approve/Reject), Keyboard Shortcuts modal (`?`), persistent Global Emergency Stop (`Ctrl+Shift+E`), and Offline Banner with Reconnect.
  - Context-aware Right Inspector (`Ctrl+I`, closed by default when idle) adapting to active workspace context.

## 2. Shared UI Primitives (`src/components/ui/`)

- `WorkspacePrimitives.tsx`: `SurfaceCard`, `SurfacePanel`, `StatusPill`, accessible `TabBar` (`role="tablist"`/`role="tab"`), `MetricTile`, `ActionButton`, `EmptyState`, `LoadingState`, `ErrorBanner`, `UnavailableState`, `OfflineBanner`, and zero-dependency `VirtualList`.
- `MarkdownRenderer.tsx`: Safe Markdown parser with inline citations (`[C1]`/`[1]`), tables/lists/blockquotes, and syntax-highlighted code blocks with line numbers and one-click Copy.
- `ErrorBoundary.tsx`: Route-level and top-level error recovery boundaries.

## 3. Living 3D AI Core (`src/components/core/`)

- `coreStates.ts`: Pure TypeScript state specs (15 backend states) decoupled from Three.js so shell/non-3D routes never pull WebGL into their initial bundle.
- `LivingCoreCanvas.tsx` (lazy-loaded) + `JarvisCore3D.tsx`: Custom GLSL liquid-glass + Fresnel + Fibonacci neural particles with iGPU Eco mode (`lowPowerMode`), DPR capping, and viewport visibility pause.
- `WebGLFallbackBlob.tsx`: Smooth radial-glass 2D Canvas fallback that halts `requestAnimationFrame` completely under `prefers-reduced-motion: reduce`.

## 4. Production Build & Playwright Verification ([Historical browser evidence](JARVIS_FINAL_WALKTHROUGH.md#archive))

- TypeScript check (`npm run typecheck`): **0 errors**.
- Vite production build (`npm run build`): **4.52s**, `2,791` modules; Three.js isolated in lazy `LivingCoreCanvas-*.js`; CSS `16.47 kB` gzip.
- Playwright E2E + Accessibility + Responsive verification against live FastAPI backend: **49/49 passed**, **0 uncaught JS errors**, **0 API 404 mismatches**, **0 unlabeled buttons**, **FCP 604 ms**, zero horizontal overflow on desktop (`1440×900`) and mobile (`390×844`).
