# Jarvis OS

Jarvis is a Python assistant with a React workspace, a policy-controlled tool executor, project memory, scheduling and optional Windows desktop automation.

**Release verdict — NOT_READY.** The [consolidated walkthrough](JARVIS_FINAL_WALKTHROUGH.md) lists the local evidence, open acceptance gates, screenshots and recovery procedures. The latest Windows audit passed 39 of 40 scoped scenarios. Previous-client compatibility remains incomplete. The live voice check passed with the Intel laptop mic and AB13X earphones. Wake recognition failed with the headset mic. See the [release gates](JARVIS_FINAL_WALKTHROUGH.md#c23) for remaining desktop, model and integration limits.

## What ran locally

- Authenticated HTTP requests, approval-bound file writes and replay rejection
- SQLite memory backup and restore, a scheduled reminder and an approved tool workflow across process restarts
- Document search and deletion, cited research from a supplied excerpt and an interactive code graph
- A limited authenticated MCP host and client, including disconnect handling
- Companion registration, single-use Chrome reconnect tickets and revocation of a temporary scoped device on loopback
- Chrome navigation across 30 workspace entries, live approval and pause states, receipt filtering and offline recovery
- Local OpenVINO text streaming, provider fallback, model selection and Stop
- [Spoken wake and local reply](JARVIS_FINAL_WALKTHROUGH.md#c10) with a selected playback device, live WebGL response and Stop
- Native Unicode typing in isolated Notepad and Chrome windows, including focus loss, emergency stop and an approved Notepad stream with pause, resume and cancellation
- Project indexing, diff previews, single-use approvals bound to the source revision and a pytest run in a temporary Git worktree

![Jarvis command workspace](docs/images/jarvis-command.png)

## Quick start

Use Python 3.11+, Node and npm. Windows x64 is needed for the native engine. The audit used Python 3.11.15, Node 24 and npm 11. The SQLite driver comes with the development extra. Local model exports, native C++ tools and external accounts are optional for web startup. Use a fresh checkout and keep the deployment secret private.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Push-Location jarvis/frontend
npm.cmd ci
npm.cmd run build
Pop-Location
New-Item -ItemType Directory -Force -Path build/local/files | Out-Null
$env:JARVIS_REQUIRE_AUTH = "true"
$env:JARVIS_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:JARVIS_DEPLOYMENT_PROFILE = "personal_prod"
$env:JARVIS_DATABASE_URL = "sqlite+aiosqlite:///./build/local/jarvis.db"
$env:JARVIS_AUTO_MIGRATE = "true"
$env:JARVIS_FILE_ROOT = (Resolve-Path build/local/files).Path
$env:JARVIS_START_BRIDGES = "false"
$env:EMBEDDINGS_ENABLED = "false"
jarvis serve --host 127.0.0.1 --port 8000
```

Check [readiness](http://127.0.0.1:8000/api/health/ready) and open the [local workspace](http://127.0.0.1:8000/). Connect using the API key tab with the private value from the server shell. Stop with Ctrl+C. Keep the same key and URL across restarts. Configure a provider before using generative chat. See [model configuration](JARVIS_FINAL_WALKTHROUGH.md#c7) and review [.env.example](.env.example) before enabling optional services. The local setup disables embedding downloads and automatic bridge startup.

## Windows companion relay

When the backend has no local Windows engine, the paired desktop app can relay desktop requests. To allow this, set `$env:JARVIS_DESKTOP_RELAY = '1'` in PowerShell before starting the Windows companion from that session. This shares window and focus metadata with the configured server. Use a trusted server only. Screen capture, clipboard reads and input require local consent. Restart the app without this setting to disable the relay. Use a local Windows backend for live model streaming. Physical relay verification is pending.

## Working with a project

Set `JARVIS_FILE_ROOT` to a dedicated project directory before starting the server. Engineering → Project & Files indexes that directory. Open a file, review a change in Coding Workspace, request approval, then apply the reviewed patch. The file must still match the preview. Terminal & Tests executes trusted pytest targets with the server account’s permissions. See the [disposable project exercise](JARVIS_FINAL_WALKTHROUGH.md#c14).

## Repository

| Directory | Purpose |
| --- | --- |
| [jarvis/server](jarvis/server) | FastAPI routes, authentication and event streams |
| [jarvis/brain](jarvis/brain), [team](jarvis/team), [router](jarvis/router) | Orchestration, agent runtime and model selection |
| [jarvis/tools](jarvis/tools), [plugins](jarvis/plugins), [security](jarvis/security) | Capability discovery, policy and approvals |
| [jarvis/memory](jarvis/memory), [database](jarvis/database) | Retrieval, Graphify, SQLAlchemy and migrations |
| [jarvis/frontend](jarvis/frontend) | React, TypeScript, Vite, Three.js, Tauri and Android |
| [jarvis/automation/desktop](jarvis/automation/desktop) | C++20, Win32 and Python desktop control |
| [tests](tests) and [docs](docs) | [Verification commands](JARVIS_FINAL_WALKTHROUGH.md#c16), [API contracts](docs/engineering/API_CONTRACTS.md) and [Google setup](docs/google_setup_guide.md) |

## License

The [project metadata](pyproject.toml) declares MIT. Author credit belongs to Hrishikesh Vuppala.
