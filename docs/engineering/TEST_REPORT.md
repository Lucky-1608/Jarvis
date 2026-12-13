# Test report · 2026-12-13

Windows, CPython 3.11.15, uv 0.11.25, Ruff 0.17.3, Node 24.16.0 and npm
11.16.0. The workflow specifies Node 22 for CI. This was a local run.
The test selection excluded one interactive desktop test by full node ID.

| Check | Observed result |
| --- | --- |
| Locked installs | `uv sync --locked --python 3.11 --extra dev` installed 153 packages. `npm.cmd ci --no-audit --no-fund` added 357. Lockfiles unchanged. |
| Original tests at `8a754f9` | 65 passed, 1 deselected in 115.39 s after resolving a temporary directory problem. |
| Inventory and approval checks at `dbd1670` | Five security and integration cases passed including two new checks. |
| Expiry regression before repair | The new test failed at `recent?limit=2`. The expired row displaced an active entry. |
| Focused verification at `261428d` | Seven passed in 20.32 s, including the existing memory and snapshot test. |
| Final suite at `261428d` | **68 passed, 1 deselected, 0 failed, 0 errors in 56.28 s**. No tests skipped. |
| Configuration regression at `86eab8e` | Baseline collection failed with the host's `OPENCODE=1`. Four focused settings cases passed after the alias guard: ambient names ignored, provider prefixes, root scalars and namespaced overrides. |
| Final suite at `c53265b` | **72 passed, 1 deselected, 0 failed, 0 errors in 67.17 s**, run with `OPENCODE=1` still exported. |
| Python compilation and required lint | Passed. Ruff also passed on `tests/test_security_and_e2e.py` and `jarvis/memory/time_travel.py` individually. |
| Full backend lint | Exit 1. The count fell from 1,145 to 1,140. There are 19 remaining findings in `memory_manager.py`. |
| SQL compilation | SQLite and PostgreSQL asyncpg dialects compiled the active-row condition with a UTC cutoff before ordering and limit. Only SQLite executed the query against a database. |
| Frontend | TypeScript and Vite passed. 2,797 modules transformed. Vite warned about the 938.54 kB minified AppShell chunk (253.35 kB gzip). |
| Specialist completion pass | **20 passed** in 7.63 s across 14 specialist registration contracts, three deterministic workflow cases, inventory parity and the A01–A56 role test. |
| Final specialist pass | **90 passed, 1 deselected, 0 failed** in 118.50 s, including the new specialist suite. |
| GitHub review repair (`tests/test_github_review_tool.py`) | **5 passed** in 2.55 s. Ruff passed on `jarvis/plugins/github_integration/tools.py` and test file. |
| Notion publisher repair (`tests/test_notion_markdown_publisher.py`) | **5 passed** in 2.21 s. Ruff passed on `jarvis/plugins/markdown_publisher/tools.py` and test file. |

Final JUnit counts were 21 gateway, 15 unified intelligence, 10 reminders,
7 production upgrade, 6 security and integration, 5 demos, 2 native desktop,
1 companion and 1 collaboration evaluation. Test times are wall-clock observations
from different runs and are unsuitable for a performance comparison.

## Reproduce from the Jarvis root in PowerShell

```powershell
uv sync --locked --python 3.11 --extra dev
$env:PYTHONUTF8 = "1"
$env:PYTHON_DOTENV_DISABLED = "1"
$env:HF_HUB_OFFLINE = "1"
$isolated = ".venv/pytest-$([guid]::NewGuid().ToString('N'))"
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q --tb=short `
  --basetemp="$isolated" --junitxml=.venv/verified.xml `
  --deselect=tests/test_native_desktop_engine.py::test_native_win32_dll_and_live_notepad_typing
.\.venv\Scripts\python.exe -m compileall -q -x "frontend" jarvis/
.\.venv\Scripts\ruff.exe check --ignore E501 jarvis/automation/reminders.py `
  jarvis/server/auth.py jarvis/server/companion_manager.py jarvis/server/routes/reminders.py tests/
.\.venv\Scripts\ruff.exe check jarvis/ --statistics
Push-Location jarvis/frontend
npm.cmd ci --no-audit --no-fund
npm.cmd run typecheck
npm.cmd run build
Pop-Location
```

Use a clean checkout with no live credentials. Each pytest invocation needs
its own fresh temporary path because pytest clears an existing base directory.
The first attempt hit Windows access denial in the default pytest directory
(8 passed, 57 setup errors, 1 deselected). A fresh directory under `.venv`
resolved it. The final suite ran inside the sandbox.

The local JUnit reports are in the ignored `.venv` directory. No live messages,
external tool writes, native GUI input or hosted database changes were part of
the checks. Docker, native packaging and live-provider verification are outside
this result. See [blockers](BLOCKERS.md). The configuration case is recorded in
the [scoped record](SCOPED_CONFIG_ENV_ISOLATION.md).
