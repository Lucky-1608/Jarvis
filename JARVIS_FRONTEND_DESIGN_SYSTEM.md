# JARVIS OS — FRONTEND DESIGN SYSTEM & ARCHITECTURE

## 1. Visual Language & Spatial Tokens (`jarvis/frontend/src/index.css`)

- **Palette & Surfaces**: Inspired by `VAS.AI` dark architectural telemetry surfaces (`#060a10` deep obsidian canvas, `#0c131d` elevated panel, subtle `rgba(255,255,255,0.08)` hairline borders, refined slate text `#e2e8f0` / `#94a3b8`) combined with crisp cyan (`#38bdf8`) and semantic state accents (amber for `awaiting_approval`, emerald for `success`, rose for `error`).
- **Typography**: Inter / system UI body typography paired with tabular monospace telemetry numbers and code blocks; reduced visual clutter, no decorative filler particles or fake telemetry widgets.
- **Navigation Shell (`src/components/layout/AppShell.tsx`)**:
  - Collapsible navigation rail with organized operational groups (Command, Workspace, Intelligence, System).
  - Global Command Palette (`Ctrl+K` / `Cmd+K`), notification/approval indicators, and persistent global **Emergency Stop** button calling `POST /api/desktop/cancel`.
  - Context-aware collapsible right inspector surfacing live session/state/agent status without obscuring main workspaces.

## 2. Shared UI Primitives (`src/components/ui/`)

- `WorkspacePrimitives.tsx`: reusable stat tiles, section frames, action buttons, and density-calibrated cards matching `PageShell.tsx` and `StateIndicator.tsx`.
- `ErrorBoundary.tsx`: React Error Boundary wrapping workspace routes so runtime page errors degrade gracefully with recovery actions instead of crashing the shell.

## 3. Living 3D AI Core (`src/components/core/`)

- **Components**: `LivingCoreViewport.tsx` (lazy WebGL + viewport visibility pause + reduced-motion/low-power toggles), `JarvisCore3D.tsx` (React Three Fiber + custom GLSL vertex/fragment shaders), `WebGLFallbackBlob.tsx` (lightweight SVG/CSS fallback when WebGL or low-power mode is active).
- **Shaders (`src/components/core/shaders/livingCoreShaders.ts`)**: GPU simplex/fbm organic fluid displacement, Fresnel rim glow, internal refraction-like luminescence, and instanced neural energy particles (`Adaptive` particle count based on low-power toggle and device DPR capped cleanly).
- **Real Backend States (`src/store/jarvisStore.ts`)**: drives 15 distinct colors/turbulence/pulse profiles from real backend HUD SSE events (`idle`, `listening`, `transcribing`, `thinking`, `planning`, `researching`, `coding`, `executing`, `desktop_typing`, `speaking`, `awaiting_approval`, `paused`, `success`, `error`, `offline`).
- **Audio Reactivity (`src/hooks/useAudioAnalyzer.ts`)**: Web Audio API `AnalyserNode` binding real microphone amplitude/frequency bands during voice capture and playback into core uniform parameters.

## 4. Production Workspaces (`src/pages/` & `src/App.tsx`)

All 30 requested workspace views are organized across cohesive routed workspaces and contextual sub-tabs (`Command Center`, `Chat`, `Voice`, `Agents`, `Desktop Control + Live Screen`, `Workflows + Automation Builder (React Flow)`, `Developer Studio + Monaco Editor + Worktrees`, `Research Lab + Bookmarks/Search`, `Memory + Knowledge Graph + Experience + Time-Travel + Digital Twin`, `Personal Tracker + Goals/Tasks/Habits/Invoices`, `Tools + Plugin Catalog + Integrations`, `Trust & Safety + Approvals`, `System Monitor + Execution Logs + Diagnostics + Self-Heal`, `Settings + Models/Providers`).

## 5. Production Build Output (`vite build` + `tsc --noEmit`)

- TypeScript check (`tsc -p tsconfig.json --noEmit`): **0 errors**.
- Production bundle built cleanly in **7.90s** (`2,797` modules transformed), with lazy route splitting (main entry `index-*.js` reduced from `1,551 kB` baseline to `359.02 kB` gzip `112.95 kB`; React Flow, Monaco, and Three.js isolated in their lazy route chunks).
