# Verification report

The release candidate is **not approved for production**. The code pin is 8d5c337.
All database fixtures used disposable state. Provider scripting exercises real routing,
policy, graph persistence and HTTP handlers. It cannot establish model identity or quality.

| ID | Scope | Observed result |
| --- | --- | --- |
| B | [Baseline checks and build commands](../audits/2026-12-13-c53265b/BASELINE_TEST_REPORT.md) | c53265b had 72 passes, one interactive deselection. The 4f3ccb3 follow-up had 90 passes. TS and Vite, Node syntax, Cargo check, Android debug and MSVC passed at baseline. Docker engine access was unavailable. Client builds were not repeated at the later code pin. |
| C | tests/test_core_contracts.py and tests/test_unified_intelligence.py | Named routing, real local statistics, rejected work, typed review, revision budget, invalid graphs, pause, resume, cancellation, handoff, delegated permissions, retry, recovery and approval replay passed. |
| S | tests/test_core_security.py and tests/test_security_and_e2e.py | Concurrent refresh had one winner. Logout, device restrictions, tenant lists, replay, changed actions, evidence write failure, emergency persistence and legacy flags passed. Four failures caused by comparing timezone-aware and SQLite-naive timestamps during ORM synchronization were corrected by fetching updated rows. Focused rerun passed 37 checks. |
| N | tests/test_desktop_contracts.py, test_desktop_authority.py and test_native_desktop_engine.py | Split surrogate pairs, CRLF, whitespace, non-reentrancy, stalled producer, early consumer failure, cancellation, simulated injection failure, emergency, approval binding, redaction and native invalid-argument checks passed. No real UIPI violation was attempted. |
| L | Windows interactive run during 6cb8a85 development | Notepad and Chrome passed twice with real native events and application readback. VS Code skipped. Its final UIA control was a button, type 50000. No text was sent there. The three are opt-in and excluded from the ordinary results. Later gateway changes were covered by isolated tests. |
| F1 | Clean archive 2e226f2, pytest temporary path inside Morphy Vault | 160 passed, 3 failed, 3 skipped in 71.24 s. All failures were the bounded coding-agent invocation, timeout and cancellation cases in tests/test_extension_platform.py:570-626. The launcher splits its argument string at whitespace, so the interpreter exited with code 2. |
| F2 | Same revision and selection with a space-free TEMP base | 163 passed, 3 skipped in 63.17 s. This isolates a defect. The runner still needs a fix by its owner. |
| F3 | Clean archive 8d5c337 with a space-free TEMP base | **164 passed, 3 skipped in 85.05 s**. The extra regression exercises generic desktop tool approval and redaction. All skips require interactive consent. |
| D | Explicit tests/audit_agent_dispatch.py at 8d5c337 | **1 passed in 9.23 s**. 39 of 39 authenticated specialist dispatch paths, 57 roles, 155 enabled tools and one named spawn. Separate from F3. |
| Q | CPython 3.11.15 compileall and uv pip check | Passed. 153 installed packages compatible. Compatibility is distinct from vulnerability review. |
| R | Ruff | CI targeted check failed on two N818 diagnostics in tests/test_voice_audio_telemetry.py:70,135. Full jarvis check reported 1,122 diagnostics. Codex paths with E501 excluded reported 19 in server/app.py and planner/planner.py. |
| P | Pyright 1.1.414 | 649 errors and two warnings across 289 analyzed files. The archive config points venvPath to the repository virtual environment. The project suppresses missing import diagnostics. Much of the debt involves untyped ORM columns. |
| A | Bandit application scan | 108 signals, 99 low, nine medium and zero high over 38,813 lines. This is a static signal count, not a dependency vulnerability assessment. |
| W | Native build | MSVC x64 build.bat passed. DLL SHA-256 6DE3632C2554E23CC4426CE2ED5CF27353B1732E0159C64B67D0EB7051B81031. GDI, WGC and DXGI output on a live display still need authorized acceptance. |

## Reproduce the final noninteractive checks

Use a fresh export without user credentials. Run from the repository root in PowerShell.
Use the installed development environment or the pinned setup in the baseline report.

```powershell
$run = "codex-" + [guid]::NewGuid().ToString("N")
$python = (Resolve-Path .venv/Scripts/python.exe).Path
$ruff = (Resolve-Path .venv/Scripts/ruff.exe).Path
New-Item -ItemType Directory -Force target | Out-Null
git archive --format=zip --output="target/$run.zip" 8d5c337
& $python -m zipfile -e "target/$run.zip" "target/$run"
Set-Location "target/$run"
$env:PYTHON_DOTENV_DISABLED = "1"
$env:HF_HUB_OFFLINE = "1"
$env:JARVIS_DESKTOP_ACCEPTANCE = "0"
& $python -m pytest -p no:cacheprovider -q -rs --tb=short --show-capture=no --basetemp="$env:TEMP/$run"
$env:JARVIS_AUDIT_OUTPUT = "../$run.json"
& $python -m pytest -p no:cacheprovider -q tests/audit_agent_dispatch.py
& $python -m compileall -q jarvis tests
uv pip check --python $python
& $ruff check --ignore E501 jarvis/automation/reminders.py jarvis/server/auth.py jarvis/server/companion_manager.py jarvis/server/routes/reminders.py tests/
& $ruff check jarvis/ --statistics
(Get-Content -Raw pyrightconfig.json).Replace('"venvPath": "."','"venvPath": "../.."') | Set-Content -Encoding ascii pyright.integration.json
npx.cmd --yes --package=pyright@1.1.414 -- pyright --project pyright.integration.json --pythonpath $python jarvis tests
bandit -q -r jarvis -x jarvis/frontend,jarvis/telegram-bridge,jarvis/whatsapp-bridge
```

To reproduce F1 use the same export recipe at 2e226f2 and a unique new
pytest base under a path containing spaces. Keep raw reports outside Git.
Run [interactive checks](NATIVE_DESKTOP_ENGINE.md) only on an authorized desktop.
