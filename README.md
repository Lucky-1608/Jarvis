<div align="center">

# 🌊 Jarvis OS

**A self-hosted digital secretary for chat, reminders, and device workflows.**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-WebSocket-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Kotlin](https://img.shields.io/badge/Android-Kotlin-3DDC84?style=flat-square&logo=android&logoColor=white)](https://kotlinlang.org)
[![Postgres](https://img.shields.io/badge/Database-PostgreSQL-336791?style=flat-square&logo=postgresql&logoColor=white)](https://postgresql.org)
[![pgvector](https://img.shields.io/badge/Vector_DB-pgvector-FF6F00?style=flat-square)](https://github.com/pgvector/pgvector)
[![License](https://img.shields.io/badge/License-MIT-blue?style=flat-square)](pyproject.toml)

Jarvis brings a React dashboard, voice, messaging bridges, and companion devices to a self-hosted backend. The verified local milestone is a private Telegram reminder that survives restart and reports a durable delivery outcome.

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

An assistant I used once reported *"Task scheduled successfully"* with no row in the database. That experience shaped Jarvis’s goal of recording what it did and showing the evidence behind its response.

---

## 🏗️ Core Architecture

```text
Dashboard and bridge chat  ->  FastAPI  ->  Jarvis brain and tool registry
Voice and companion apps   ->  REST and dedicated WebSocket routes
Private Telegram /remind   ->  Reminder API  ->  SQLite  ->  Worker  ->  Telegram bridge
REST or streaming chat     ->  /reminder <id>  ->  Stored receipt
```

Chat uses `/api/chat` and `/api/chat/stream`. Dashboard events use `/api/hud/ws`, and companion devices use `/api/ws/companion`. The [audit and runbook](docs/secretary-milestone.md) trace the complete paths and document the remaining policy gaps.

---

## Telegram reminder milestone

The owner sends `/remind 2030-01-01T09:00:00+05:30 Read the fixture receipt` in their private Telegram chat. Jarvis checks the bridge credential and chat identity, saves the schedule, and reads it back before acknowledging it. This command uses no model. The worker claims the due reminder from SQLite, and a repeated Telegram message ID returns the existing schedule. Use `/reminder <id>` in chat or `GET /api/reminders/{id}` for the persisted outcome.

Run the local fixture with a fake Telegram identity and fake bridge. It verifies the saved schedule, restarts the worker, and checks that competing workers and a repeated run produce one send and a durable receipt.

```bash
python -m pytest -p no:cacheprovider -q -s tests/test_reminders.py::test_demo_telegram_reminder_survives_restart
```

A rejected send is `failed`. A lost reply or missing independent evidence is `unknown`, and the worker leaves that attempt for review. The live adapter can record Telegram’s acknowledgement as provider acceptance. Live delivery remains unverified. See the [demo and recovery runbook](docs/secretary-milestone.md#fake-telegram-demo).

## ✨ Capabilities

| Capability | How it works |
|---|---|
| **Messaging and briefings** | Telegram Bot API and WhatsApp Baileys bridges are present. The reminder flow has a verified fixture. Live messaging and briefings were outside that verification. |
| **Workflows and evidence** | Legacy tools and workflows use in-memory Truth Seals. Durable evidence is currently implemented for Telegram reminders. |
| **Companions** | Desktop and Android companions connect via WebSocket. Replies are bound to the selected connection and task. Device pairing and on-hardware verification remain open. |
| **Reasoning** | The router registers OpenAI-compatible Oracle Ollama Gateway (`ollama_gateway`), Ollama Cloud (`ollama_cloud`), OpenCode, NVIDIA NIM, Groq, and Gemini. When `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, and `OLLAMA_API_KEY` are all set (and `AI_PRIMARY_PROVIDER` is not explicitly overridden), `ollama_gateway` becomes the default primary for chat, reasoning, coding, vision, and tool calls with automatic fallback to existing providers. |
| **Memory** | Memory uses SQL with PostgreSQL/pgvector or the local SQLite path. Embeddings can use a local model or configured Jina API. Scoped, cited retrieval remains open. |
| **Voice and vision** | Cloud speech adapters and vision tools are present. A strict offline speech profile and execution-time capture and upload permission remain open. Tracking and compare are demos. |

---

## 🛠️ Prerequisites

- Python 3.11+ and `pip`.
- Node.js 22 and `npm` for the frontend and bridges, matching CI.
- PostgreSQL with `pgvector` if using PostgreSQL-backed memory. The local setup can use SQLite.

---

## 🚀 Installation & Setup (Local)

**1. Clone the repository**
```bash
git clone https://github.com/Lucky-1608/Jarvis.git
cd Jarvis
```

**2. Set up the backend**

Create and activate a virtual environment, then install the backend and test dependencies.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

On Windows PowerShell, activate the environment with `.\.venv\Scripts\Activate.ps1`. Copy `.env.example` to `.env` and replace the example values for the integrations you use. For SQLite, set `JARVIS_DATABASE_URL=sqlite+aiosqlite:///jarvis.db` or remove the example PostgreSQL value. For PostgreSQL, provision the `vector` extension before startup.

**3. Start the backend**

If using Telegram or WhatsApp, install the dependencies in the respective `jarvis/telegram-bridge` or `jarvis/whatsapp-bridge` directory with `npm install`. The API server starts the bridges as child processes.

```bash
jarvis serve --host 127.0.0.1
```

**4. Start the frontend**

In a second terminal, from the repository root, run the frontend dev server.

```bash
cd jarvis/frontend
npm ci --legacy-peer-deps
npm run dev
```

The dashboard opens at `http://localhost:3000` and the API listens at `http://127.0.0.1:8000` by default. The dashboard’s current sign-in screen uses the configured `JARVIS_SECRET_KEY` and stores it in the browser. The [deployment matrix](docs/secretary-milestone.md#configuration-migration-and-rollback) documents the setup behind a gateway and remaining hosted security work.

---

## ⚙️ Environment Configuration

| Area | Configuration |
| --- | --- |
| Owner access | Use a loopback bind for local mode. Behind a remote gateway, set `JARVIS_REQUIRE_AUTH=true` and a deployment-managed `JARVIS_SECRET_KEY`. Set `JARVIS_BROWSER_ORIGINS` to the exact origins for a separately hosted dashboard. |
| Telegram reminders | Opt in with `JARVIS_TELEGRAM_REMINDERS=true`, set `TELEGRAM_BOT_TOKEN` and the numeric `TELEGRAM_OWNER_ID`, and supply a separate random `TELEGRAM_REMINDER_BRIDGE_TOKEN` of at least 32 characters. Keep the bridge on `127.0.0.1`. |
| Reminder storage | Startup creates the reminder schema in `JARVIS_REMINDER_DB`, which defaults to `data/reminders.sqlite3`. Keep this file on a persistent local disk and restrict access to the service account. |
| Reasoning | Set `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, and `OLLAMA_API_KEY` to make `ollama_gateway` the default primary provider (with `OLLAMA_MAX_TOKENS=1024` and `OLLAMA_MAX_CONTEXT_TOKENS=4096` kept modest for a CPU VM). Leave `AI_PRIMARY_PROVIDER` unset (or `auto`) to enable auto-primary, or set an explicit provider (e.g. `AI_PRIMARY_PROVIDER=groq` or `ollama_cloud`) to override. Configure fallback providers in `AI_FALLBACK_PROVIDERS`. |
| Azure Ollama Gateway | In Azure App Service (`jarvisOs` -> Configuration -> Application settings), set `OLLAMA_BASE_URL=https://jarvis-ollama-in.duckdns.org/v1`, `OLLAMA_MODEL=qwen3.6:35b`, and `OLLAMA_API_KEY=<secret>` (never commit the key). Leave `AI_PRIMARY_PROVIDER` and `VISION_PROVIDER` unset (or `auto`) so `ollama_gateway` becomes primary while existing providers remain fallbacks. **To revert without a code rollback:** either set `AI_PRIMARY_PROVIDER=ollama_cloud` (or `groq`/`nvidia`) and `VISION_PROVIDER=ollama_cloud` in Azure App Settings and restart, or remove `OLLAMA_API_KEY` and restart. |
| Other integrations | See [`.env.example`](.env.example) for WhatsApp, OAuth, and cloud speech settings. Keep real credentials and bridge sessions out of Git. |

Public readiness is `GET /api/health`. Use authenticated `GET /api/health/details` for subsystem details. Browser session migration, OAuth owner binding, and generalized action approvals remain open. To roll back reminders, disable `JARVIS_TELEGRAM_REMINDERS`, restart, and retain the SQLite file. See the [backup and rollback steps](docs/secretary-milestone.md#configuration-migration-and-rollback).

---

## 💻 CLI Reference

The `jarvis` CLI acts as your control center for managing the OS.

| Command | Description |
|---------|-------------|
| `jarvis serve` | Starts the API server (use `--reload` for development, `--host` and `--port` to configure) |
| `jarvis chat` | Starts an interactive, terminal-based chat session with Jarvis |
| `jarvis voice` | Starts voice assistant (`--mode` can be `push-to-talk`, `wake-word`, or `continuous`) |
| `jarvis status` | Displays system health, tool registration status, memory stats, and provider latency |
| `jarvis tools` | Lists all registered tools and their capabilities |

---

## 📂 Project Structure

```text
Jarvis/
├── jarvis/                     # 🐍 Core Python Backend
│   ├── analytics/              # Performance and telemetry
│   ├── automation/             # Automated tasks (e.g., Email Briefings) and desktop/browser scripts
│   ├── brain/                  # Core LLM processing and routing logic
│   ├── cli/                    # CLI command definitions
│   ├── database/               # SQLAlchemy models and migrations
│   ├── frontend/               # ⚛️ React/Vite Frontend
│   ├── integrations/           # Third-party service API wrappers
│   ├── memory/                 # Vector DB and episodic memory modules
│   ├── providers/              # API wrappers for LLMs (OpenCode, Nvidia, Gemini, etc.)
│   ├── server/                 # FastAPI configuration and endpoints
│   ├── tools/                  # Extensible tool functions the AI can execute
│   ├── voice/                  # Voice assistance components (TTS, STT, Wake-word)
│   ├── whatsapp-bridge/        # WhatsApp Baileys integration
│   └── telegram-bridge/        # Telegram Bot integration
├── data/                       # Optional local reminder database and runtime files
├── docs/                       # Additional documentation
├── tests/                      # Fake reminder, auth, and companion regression tests
├── Dockerfile.backend          # Backend container specification
├── pyproject.toml              # Python project metadata and dependencies
└── README.md                   # This file
```

---

## 🤖 Development

Run backend tests from the repository root with `python -m pytest`. The reminder and companion fixtures use fake credentials and transports. From `jarvis/frontend`, run `npm run build` for TypeScript checking and a production bundle. CI runs both and enforces Ruff on the milestone paths. The [audit](docs/secretary-milestone.md#next-pr) lists the remaining hardening and channel-parity work.

---

## 📜 License

The project metadata specifies MIT. See [`pyproject.toml`](pyproject.toml).
