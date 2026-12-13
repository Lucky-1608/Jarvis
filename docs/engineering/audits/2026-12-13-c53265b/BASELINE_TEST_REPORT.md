# Baseline test report · 2026-12-13

## Revision and controls

Pinned application revision `c53265b6364a6a707f0bd0a1cc067ffa7c608de4`.
The starting checkout `86eab8e` had 68 passing noninteractive tests. Two
concurrent commits changed settings and pytest configuration and added
four tests. The rerun used a separate export of the newer revision.
Frontend, bridge, Android, Tauri and native files were identical across
these two revisions. Later specialist changes are outside these counts.

Windows, CPython 3.11.15, uv 0.11.25, Ruff 0.17.3, Pyright 1.1.414,
Node 24.16.0, npm 11.16.0, Vite 8.2.1, Rust/Cargo 1.96.0, Gradle 9.9.1
and Visual Studio 2022 x64 Build Tools were used. CI uses Node 22.
The initial Docker probe and a host check both found no running engine pipe.

## Executed checks

| ID | Check | Result |
| --- | --- | --- |
| T01 | Original pytest selection at `86eab8e` | 68 passed, one deselected, 55.71 s. |
| T02 | Clean run at `c53265b` | **72 passed, one deselected, zero failures, errors or skips, 62.11 s**. |
| T03 | Same selection with method-entry observation | 72 passed, one deselected, 76.92 s. The observed registered classes matched the earlier 68-test trace. |
| T04 | CLI help, Python compilation and installed Python dependency check | CLI command discovery passed. Compilation passed. `uv pip check` found compatible requirements across 153 installed packages. |
| T05 | CI targeted Ruff rule set and full backend Ruff | Target passed. Full check failed with 1,139 diagnostics at the pinned revision, down from 1,140 at the start. Broad lint is nonblocking in CI. |
| T06 | Pyright over `jarvis` and `tests` | **593 errors, three warnings in 269 files analyzed**. The original 268-file export also reported 593 errors. The project suppresses missing import reports. |
| T07 | Bandit 1.9.4 on Python application sources | 111 signals across 33,745 analyzed lines, 102 low, nine medium, zero high, zero scanner errors. See [security review](SECURITY_FINDINGS.md). |
| T08 | Frontend type check, production build and `npm ls --depth=0` | Passed. 2,797 modules, 9.67 s. AppShell was 938.54 kB minified, 253.35 kB gzip. The build raised a chunk warning. |
| T09 | Both bridge entry scripts | `node --check` passed for each. No sessions started or messages sent. |
| T10 | Rust companion | `cargo check --locked --offline --jobs 2` passed. No installer, code signing, GUI launch or update execution. |
| T11 | Android | Isolated Capacitor sync and offline `:app:assembleDebug` succeeded. 69 tasks, 56 s. Kotlin and Gradle deprecation warnings remain. No emulator or device install. |
| T12 | Native desktop | Copied the build script and C++ source to an empty output directory. MSVC x64 produced a 280,064-byte DLL. The checked-in DLL was untouched. |
| T13 | Container and Azure | BLOCKED_EXTERNAL_DEPENDENCY for Docker. Deployment workflow inspected only. No release triggered. |
| T14 | Both bridge lockfiles | Offline npm dry runs exited zero, planning 188 Telegram and 119 WhatsApp packages. WhatsApp root version and Baileys range differ between manifest and lock metadata. Resolved Baileys 6.7.23 satisfies the manifest. |

**T02 composition.** Gateway 21, unified intelligence 15, reminders 10,
production upgrade 7, security and integration 6, demos 5, environment
isolation 4, native desktop 2, companion 1 and collaboration evaluation 1.
This is a test count. It does not imply every feature or endpoint is verified.

Pyright diagnostics include 62 in `memory_manager.py`, 51 in `cli.py` and
50 in `planner.py`. Review ORM typing separately from actual call mismatches.
The two Ruff F821 cases are unresolved type names in
`jarvis/automation/browser/engine.py:27` and
`jarvis/memory/graphify_memory.py:24`. Passing compileall does not validate
these type expressions.

## Additional audit experiments

Temporary pytest functions ran separately from T02, using existing
fixtures from `tests/test_unified_intelligence.py:29-159` and
`tests/test_production_upgrade.py:37-74`. The dispatch assertion passed and
the observation harness completed in 8.60 s combined. Observed failures
below are product findings. Neither function was added to the 72-test count.

| ID | Method | Observation |
| --- | --- | --- |
| P1 | After initialization, record registry objects, implementation source locations, effective descriptors, loaded providers, SQLAlchemy metadata and OpenAPI paths. | 25 specialist classes, 57 roles, 132 enabled tools, 29 loaded plugin packages, 9 registered provider types, 5 initialized providers, 38 mapped tables, 190 HTTP paths and 208 HTTP operations. |
| P2 | In the existing `runtime` fixture, for each definition name build a unique goal beginning with “Analyze repository structure and review your findings for”. Assign `script.plans[goal] = [task(0, name)]`. Use `run_chat` and retrieve `inspect(client, plan_id)`. | 25 of 25 produced a matching new fixture call, recipient handoff, `agent.completed` event and completed plan. A separate named spawn with a simple greeting returned 200 and success with zero specialist calls. An initial plain greeting-like goal did not request a workflow, so it was excluded from the controlled dispatch check. |
| P3 | With local synthetic memory, fixed test embeddings, owner context and validated inputs, call five named implementations directly. | Calculator returned 5 for 2+3. Unit conversion returned 1,000 m for 1 km. Graph query failed on missing `base_data_dir`. Vector search failed reading `SearchResult.id`. GitHub review returned success and a deferral message without submitting a review. These direct probes do not test policy dispatch. |
| P4 | Use the authenticated ASGI fixture to compare Trust Center requests with the server contract. Disable and re-enable the document parser in the isolated checkout. | Audit UI GET returned 404 while server audit GET returned 200 and `events`. Decision UI POST returned 405. Sending the UI's false pause value still left global pause true. The correct resume operation cleared it. A disabled manifest still had a listed, resolvable tool. |
| P5 | Install the existing streaming fixture as the only provider. Set recorded daily spend above a positive ceiling and compare the two router methods. | Regular chat raised `BudgetExceededError`. The stream emitted three nonempty chunks. No provider traffic or actual spend occurred. |
| P6 | Submit two synthetic 12×12 PNG frames to scene comparison and request tracking without a device. | Equal frames produced 0% difference, black versus white 100%, both HTTP 200. Tracking returned 501. No camera or screen capture occurred. |
| P7 | Parse every tracked Python file, inspect frontend API literals, compare with OpenAPI and trace WebSocket decorators separately. | Found 138 direct tool subclasses and 25 specialist subclasses. Reviewed 127 distinct method/path patterns including dynamic calls. Verified the Trust mismatches via P4. Dynamic templates do not by themselves establish broken routes. |
| P8 | Repeat the Vision button request with an empty object. Submit synthetic device indices 999999 and 999998 to the device selector and read back voice state in a separate fixture process. | Empty comparison returned 400. Both voice calls returned 200 with exactly the supplied numbers. The 4.58 s probe used no physical devices. Source search found only state and serialization references to these fields in the voice package. |
| P9 | Instantiate MemoryManager. Inject an embedding callable that raises on the first batch and returns 384 ones for each subsequent text. Call the real _embed_async method for the same text twice, then a new text. | Vector sums 0, 0, 384 and only two callable invocations. The failed result stayed in the cache. No remote model was contacted. |
| P10 | Use the existing desktop test engine with fail_focus_after=1, turbo profile, 600 wpm and queue size 64. Observe type_text tasks of 16 and 256 characters with asyncio.wait for 1.5 s each. | Both stopped after one simulated character. The short task returned an error. The long task remained pending with producer suspended at typing_scheduler.py:244 after consumer exit. Cancelled and collected the task in the isolated process. No real input was sent. |

For T03, a temporary wrapper installed `sys.setprofile` and
`threading.setprofile` before calling `pytest.main` with the same selection.
On Python call events it recorded distinct module, class and method triples
for `execute`, `execute_structured`, `chat` and `chat_stream` on Jarvis instances.
Source module and class identity distinguish the two file readers. Observation
excludes subprocesses, dynamically replaced methods and non-Python calls.
It measures method entry, never quality, success or production utilization.

## Reproduce the ordinary baseline

Use a fresh copy of the pinned revision and empty local test state. Keep
live credentials, paired sessions and production databases out of the test
environment. The interactive Windows case may fall back to an existing
Notepad window. It was explicitly deselected before execution.

```powershell
uv sync --locked --python 3.11 --extra dev
$env:PYTHONUTF8 = "1"
$env:PYTHON_DOTENV_DISABLED = "1"
$env:HF_HUB_OFFLINE = "1"
$temp = ".venv/pytest-$([guid]::NewGuid().ToString('N'))"
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q --tb=short `
  --basetemp="$temp" --junitxml=.venv/audit.xml `
  --deselect=tests/test_native_desktop_engine.py::test_native_win32_dll_and_live_notepad_typing
.\.venv\Scripts\python.exe -m compileall -q -x "frontend" jarvis/
.\.venv\Scripts\python.exe -m jarvis --help
uv pip check --python .venv/Scripts/python.exe
.\.venv\Scripts\ruff.exe check --ignore E501 jarvis/automation/reminders.py `
  jarvis/server/auth.py jarvis/server/companion_manager.py jarvis/server/routes/reminders.py tests/
.\.venv\Scripts\ruff.exe check jarvis/ --statistics
npx.cmd --yes --package=pyright@1.1.414 -- pyright --project pyrightconfig.json jarvis tests
bandit -q -r jarvis -x jarvis/frontend,jarvis/telegram-bridge,jarvis/whatsapp-bridge
node --check jarvis/telegram-bridge/index.js
node --check jarvis/whatsapp-bridge/index.js
npm.cmd --prefix jarvis/telegram-bridge ci --dry-run --ignore-scripts --offline --no-audit --no-fund
npm.cmd --prefix jarvis/whatsapp-bridge ci --dry-run --ignore-scripts --offline --no-audit --no-fund
Push-Location jarvis/frontend
npm.cmd ci --no-audit --no-fund
npm.cmd ls --depth=0
npm.cmd run typecheck
npm.cmd run build
cargo check --manifest-path src-tauri/Cargo.toml --locked --offline --jobs 2
Pop-Location
```

For T11, use a separate frontend build copy with dependencies, the compiled
web assets, Android SDK and Java 21 or compatible Android Studio runtime.
Run `cap.cmd sync android` from the frontend and
`gradlew.bat --offline --no-daemon --max-workers=2 "-PjarvisSecretKey=" :app:assembleDebug`
from its Android directory. An initial isolated copy lacked TypeScript.
Copying the existing locked dependencies resolved that setup error.
For T12 run the copied `build.bat` only in the dedicated native output copy.

## Not verified

No production database migration, model identity, real cloud completion,
browser interaction, live bridge delivery, speech device, graphical session,
signed installer, hardware benchmark or deployment was verified. Local
JUnit and analyzer outputs were excluded from version control. No package
advisory clearance is implied by installed dependency compatibility.

## Concurrent change verification · 4f3ccb3

A second clean export at `4f3ccb3b9ea57d034aa5b012299313930ab7d81c`
contained the specialist expansion and earlier audit documents. The
following checks were run separately. They supersede the specialist
counts for that revision only. Other checks above remain pinned to
`c53265b`. No uncommitted provider or knowledge changes were included.

| ID | Check | Result |
| --- | --- | --- |
| D1 | Same clean pytest command and single desktop deselection | **90 passed, one deselected in 87.92 s**. The 18 added cases cover 14 registration contracts and four direct tool tests in `tests/test_specialist_agents.py:15-91`. |
| D2 | Repeat P1–P3 and P6 with the updated registry size | 39 of 39 matching handoffs and completions in 15.66 s. Same 132 global tool names, 29 plugins, 57 logical roles. 20 agent-declared names absent from global tools. |
| D3 | Direct and routed comparison, 5.55 s | Direct DataScienceTool on values 1 through 5 returned mean 3. Through chat the tool was unavailable, the trace contained a denial and the plan still completed after the fixture reported inability. |

To reproduce D3, use the P2 fixture and a one-step Data Science Agent
plan. Set the agent's scripted worker to return a tool request for
`analyze_dataset` with `{"input":{"values":[1,2,3,4,5]}}`. Capture the
next tool message, then return a text response saying statistics were
unavailable. Compare that message and the trace with a direct
`DataScienceTool().execute` on the same input. The scripted response
models how a provider requests a tool. The implementation, registry,
policy decisions, persistence and HTTP workflow are real repository code.
D2 and D3 are additional probes outside the 90 cases.
