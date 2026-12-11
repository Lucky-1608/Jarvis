<div align="center">

# 🌊 Jarvis OS

**A self-hosted personal AI operating system for chat, autonomous workflows, reminders, research, coding, and device control.**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-REST%20%2B%20WS%20%2B%20SSE-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-19%20%2B%20TypeScript-61DAFB?style=flat-square&logo=react&logoColor=black)](jarvis/frontend)
[![Kotlin](https://img.shields.io/badge/Android-Kotlin-3DDC84?style=flat-square&logo=android&logoColor=white)](jarvis/frontend/android)
[![Supabase](https://img.shields.io/badge/Database-Supabase%20PostgreSQL-3ECF8E?style=flat-square&logo=supabase&logoColor=white)](https://supabase.com)
[![pgvector](https://img.shields.io/badge/Vector_DB-pgvector-FF6F00?style=flat-square)](https://github.com/pgvector/pgvector)
[![License](https://img.shields.io/badge/License-MIT-blue?style=flat-square)](pyproject.toml)

Jarvis brings a React/Three.js dashboard, voice & multimodal pipeline, messaging bridges, and desktop/Android companions to a self-hosted FastAPI backend backed by Supabase PostgreSQL.

</div>

---

## 📖 Table of Contents
1. [Why this exists](#-why-this-exists)
2. [Core Architecture](#-core-architecture)
3. [Telegram reminder milestone](#telegram-reminder-milestone)
4. [Capabilities](#-capabilities)
5. [Prerequisites](#-prerequisites)
6. [Installation & Setup (Local)](#-installation--setup-local)
7. [Environment Configuration](#-environment-configuration)
8. [CLI Reference](#-cli-reference)
9. [Project Structure](#-project-structure)
10. [Development](#-development)
11. [License](#-license)

---

## ❓ Why this exists

An assistant I used once reported *"Task scheduled successfully"* with no row in the database. That experience shaped Jarvis's goal of recording what it did, gating risky actions behind real approvals, and showing the evidence behind every response.

---

## 🏗️ Core Architecture

```text
React Dashboard / Tauri / Android / Bridges -> FastAPI (JWT + RBAC + Device Auth)
  -> Scoped Memory & Context -> Universal Model Router (Oracle Ollama Gateway + Fallbacks)
  -> DAG Planner -> Multi-Agent Runtime -> Policy Engine & Durable Approvals
  -> Parallel Executor & Tool/MCP Gateway -> Fail-Closed Verifier & Audit Log
  -> Supabase PostgreSQL (pgvector) -> Live WebSocket / SSE HUD Telemetry
```

Chat uses `/api/chat` and `/api/chat/stream`. Dashboard live telemetry uses `/api/hud/ws` and `/api/hud/events/stream`, and companion devices use `/api/ws/companion`. See [docs/secretary-milestone.md](docs/secretary-milestone.md) for the reminder milestone runbook and [docs/google_setup_guide.md](docs/google_setup_guide.md) for Google Workspace OAuth setup.

---

## Telegram reminder milestone

The owner sends `/remind 2030-01-01T09:00:00+05:30 Read the fixture receipt` in their private Telegram chat. Jarvis checks the bridge credential and chat identity, saves the schedule, and reads it back before acknowledging it. This command uses no model. The worker claims the due reminder from the local reminder store, and a repeated Telegram message ID returns the existing schedule. Use `/reminder <id>` in chat or `GET /api/reminders/{id}` for the persisted outcome.

Run the local fixture with a fake Telegram identity and fake bridge:

```bash
python -m pytest -p no:cacheprovider -q -s tests/test_reminders.py::test_demo_telegram_reminder_survives_restart
```

---

## ✨ Capabilities

| Capability | How it works |
|---|---|
| **Command Center & Workspaces** | React 19 + Three.js ArcReactor HUD (with Lite/reduced-motion toggle) plus code-split workspaces for Agents, Tools/MCP, Research, Developer, Automation, Personal Goals, Support, Analytics, Trust Center, Multimodal, System Monitor, Memory, and Settings. |
| **Reasoning & Model Routing** | OpenAI-compatible Oracle Ollama Gateway (`ollama_gateway`), local Ollama (`ollama_local`), Ollama Cloud (`ollama_cloud`), OpenRouter, OpenCode, NVIDIA NIM, Groq, and Gemini with 40 RPM rate limiting, circuit breakers, and automatic fallbacks. |
| **Autonomous Planning & Agents** | Editable DAG planner (`jarvis/planner`), parallel checkpointed executor (`jarvis/executor`), 24 typed specialist agents covering 48 logical roles, and bounded `Planner -> Specialist -> Reviewer -> Verifier` collaboration. |
| **Tools, MCP & Safety** | Schema-validated tool registry, JSON-RPC 2.0 MCP client adapter, SSRF-guarded REST adapter, central `PolicyEngine`, durable single-use `args_sha256`-bound approvals, fail-closed verification receipts, prompt-injection scanning, and emergency pause/revocation controls. |
| **Memory & Personal Workspace** | Supabase PostgreSQL + `pgvector` across 8 user/org/project-scoped memory categories with untrusted-content guards, user edit/delete, retention toggle, goals, deadline briefings, and timezone-aware scheduled jobs. |
| **Research, Coding & Analytics** | Multi-source cited research with contradiction detection, workspace-jailed AST repo indexing and approval-gated diff proposals, DevOps/CI log diagnostics, and read-only CSV/SQL analytics with Recharts visualizations. |
| **Voice, Vision & Multimodal** | Configurable offline-first speech probes (`faster-whisper`, `piper`, `pyttsx3`, `openWakeWord`) with cloud and automatic text fallbacks, real Pillow scene diffing, opt-in sensor controls, and a 9-step multimodal pipeline. |
| **Messaging & Companions** | Telegram Bot API and WhatsApp Baileys bridges, Tauri desktop companion, and Android companion bound via WebSocket and device tokens. |

---

## 🛠️ Prerequisites

- Python 3.11+ and `pip`
- Node.js 22+ and `npm` for the frontend and bridges
- A Supabase PostgreSQL project with the `vector` (`pgvector`) extension enabled

---

## 🚀 Installation & Setup (Local)

**1. Clone and install backend**
```bash
git clone <your-repo-url>
cd Jarvis
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
```

For a uv-managed environment, run `uv sync --locked --extra dev` from the repository root.
Use `--all-extras` to install the optional voice and automation packages as well.
For browser automation, download the Chromium build required by Playwright with
`uv run --locked --extra automation playwright install chromium`.

**2. Configure environment & Supabase schema**
```bash
cp .env.example .env
# Set JARVIS_DATABASE_URL to your Supabase PostgreSQL URI (postgresql+asyncpg://...)
# Apply supabase/migrations/20261209_jarvis_platform_29_tables_upgrade.sql in Supabase SQL Editor
```

**3. Build the frontend**
```bash
cd jarvis/frontend
npm ci
npm run build
cd ../..
```

**4. Start Jarvis**
```bash
jarvis serve --reload
```

---

## ⚙️ Environment Configuration

| Area | Key Variables |
|---|---|
| **Database (Supabase)** | Set `JARVIS_DATABASE_URL` to your Supabase PostgreSQL URI (`postgresql+asyncpg://postgres.<ref>:<pass>@aws-0-<region>.pooler.supabase.com:6543/postgres`). Supavisor pooler settings (`statement_cache_size=0`) and SSL are configured automatically in `jarvis/database/core.py`. |
| **Security & Auth** | Set unique `JARVIS_SECRET_KEY`, `JARVIS_JWT_SECRET`, and `JARVIS_ENCRYPTION_KEY`. Set `JARVIS_DEPLOYMENT_PROFILE` (`local_dev`, `personal_prod`, `business`). Set `JARVIS_AUTO_MIGRATE=false` in production after running SQL migrations. |
| **Oracle Ollama Gateway** | Set `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, and `OLLAMA_API_KEY` to make `ollama_gateway` the default primary provider (`OLLAMA_MAX_TOKENS=1024`, `OLLAMA_MAX_CONTEXT_TOKENS=4096`). Leave `AI_PRIMARY_PROVIDER` unset/`auto` for auto-primary, or override explicitly (`groq`, `ollama_cloud`, `gemini`, `nvidia`, `openrouter`). |
| **Azure App Service** | In Azure App Service (`jarvisOs` -> Configuration -> Application settings), set `OLLAMA_BASE_URL=https://jarvis-ollama-in.duckdns.org/v1`, `OLLAMA_MODEL=qwen3.6:35b`, `OLLAMA_API_KEY=<secret>`, and `JARVIS_DATABASE_URL`. To switch providers without a code rollback, set `AI_PRIMARY_PROVIDER` and restart. |
| **Telegram & WhatsApp** | See [`.env.example`](.env.example) for `JARVIS_TELEGRAM_REMINDERS`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_OWNER_ID`, `TELEGRAM_REMINDER_BRIDGE_TOKEN`, and WhatsApp bridge settings. Never commit credentials or session files. |

---

## 💻 CLI Reference

| Command | Description |
|---------|-------------|
| `jarvis serve` | Starts the FastAPI server (`--reload`, `--host`, `--port`) |
| `jarvis chat` | Starts an interactive terminal chat session |
| `jarvis voice` | Starts voice assistant (`push-to-talk`, `wake-word`, or `continuous`) |
| `jarvis status` | Displays system health, registered tools, memory stats, and provider latency |
| `jarvis tools` | Lists registered tools and their schemas |

---

## 📂 Project Structure

```text
Jarvis/
├── jarvis/                     # Core Python Backend
│   ├── analytics/              # Read-only CSV/SQL analytics engine
│   ├── automation/             # Reminders, briefings, browser & business workflows
│   ├── brain/                  # Core orchestration and JarvisBrain
│   ├── cli/                    # CLI command definitions
│   ├── database/               # SQLAlchemy models & Supabase PostgreSQL engine
│   ├── engineering/            # AST repo indexer, diff proposals & DevOps audits
│   ├── executor/               # Parallel DAG execution engine
│   ├── frontend/               # React/Vite HUD, Tauri desktop & Android companion
│   ├── integrations/           # Google Workspace & external API wrappers
│   ├── memory/                 # Scoped pgvector memory & Graphify KG
│   ├── multimodal/             # Unified 9-step multimodal pipeline
│   ├── personal/               # Goals, briefings & durable scheduled jobs
│   ├── planner/                # Editable DAG planner
│   ├── providers/              # Model adapters (Oracle Ollama, Groq, Gemini, etc.)
│   ├── research/               # Multi-source cited research engine
│   ├── router/                 # Capability-aware model router & tool selector
│   ├── security/               # JWT/RBAC, PolicyEngine, approvals, audit & guards
│   ├── server/                 # FastAPI app, auth & REST/WS/SSE routes
│   ├── support/                # Customer operations & ticketing service
│   ├── team/                   # Multi-agent registry, specialists & reviewer loop
│   ├── tools/                  # Universal tool registry, MCP & REST adapters
│   ├── verification/           # Fail-closed verifier & durable receipts
│   ├── voice/                  # Offline-first + cloud STT/TTS & wake word
│   ├── whatsapp-bridge/        # WhatsApp Baileys bridge
│   └── telegram-bridge/        # Telegram Bot bridge
├── supabase/migrations/        # Idempotent Supabase PostgreSQL SQL migrations
├── docs/                       # Google OAuth setup & secretary milestone guides
├── tests/                      # Automated regression & evaluation tests
├── Dockerfile.backend          # Non-root production backend container
├── pyproject.toml              # Python metadata and dependencies
└── README.md                   # This file
```

---

## 🤖 Development

- Backend tests: `python -m pytest -p no:cacheprovider -v`
- Native Win32 Desktop DLL (Windows x64): `cd jarvis/automation/desktop/native && .\build.bat` (see [JARVIS_NATIVE_DESKTOP_ENGINE.md](JARVIS_NATIVE_DESKTOP_ENGINE.md))
- Frontend typecheck & build (from `jarvis/frontend/`): `npm run typecheck && npm run build`

### Engineering & Audit Reports

- [JARVIS_FINAL_IMPLEMENTATION_REPORT.md](JARVIS_FINAL_IMPLEMENTATION_REPORT.md)
- [JARVIS_FULL_REPOSITORY_AUDIT.md](JARVIS_FULL_REPOSITORY_AUDIT.md)
- [JARVIS_FEATURE_TRACEABILITY_MATRIX.md](JARVIS_FEATURE_TRACEABILITY_MATRIX.md)
- [JARVIS_AGENT_INVENTORY.md](JARVIS_AGENT_INVENTORY.md)
- [JARVIS_TOOL_INVENTORY.md](JARVIS_TOOL_INVENTORY.md)
- [JARVIS_SECURITY_AUDIT.md](JARVIS_SECURITY_AUDIT.md)
- [JARVIS_FRONTEND_DESIGN_SYSTEM.md](JARVIS_FRONTEND_DESIGN_SYSTEM.md)
- [JARVIS_TEST_REPORT.md](JARVIS_TEST_REPORT.md)
- [JARVIS_PERFORMANCE_REPORT.md](JARVIS_PERFORMANCE_REPORT.md)

---

## 📜 License

MIT — see [`pyproject.toml`](pyproject.toml).
