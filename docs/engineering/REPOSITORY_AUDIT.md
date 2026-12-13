# Repository audit

## Scope and provenance

Jarvis was cloned from [Lucky-1608/Jarvis](https://github.com/Lucky-1608/Jarvis).
The clean checkout at `8a754f93aa4d51d521157ced65f14e9b2529bf00` had 488
tracked files, including 259 Python files under `jarvis/` and nine test
modules. The audit covers Windows development and in-process integration.
VAS.AI is an independent design reference. No files, dependencies or runtime
state were shared between the applications.

## Where to work

| Concern | Entry points | Evidence boundary |
| --- | --- | --- |
| Packaging and CI | `pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml` | Python 3.11 with the dev extra. CI runs pytest, targeted lint and a separate nonblocking full lint. |
| Backend | `jarvis/cli/cli.py`, `jarvis/server/app.py`, `jarvis/brain/jarvis_brain.py` | FastAPI generated 190 HTTP paths in a local OpenAPI probe. Route registration alone gives no execution evidence. |
| Runtime | `router/`, `team/`, `planner/`, `executor/`, `tools/`, `plugins/` under `jarvis/` | Startup registered three overlapping tool names. Check both implementations before editing them. |
| State and verification | `jarvis/database/`, `memory/`, `security/`, `verification/`, `events/` under `jarvis/` | Isolated SQLite fixtures exercise migrations and scoped records. Hosted PostgreSQL was outside this run. |
| Clients | `jarvis/frontend/`, `jarvis/telegram-bridge/`, `jarvis/whatsapp-bridge/` | React/Vite built locally. The native wrappers and bridge processes require separate verification. |

## Findings at the starting revision

- The testing paragraph in the checkout's `AGENTS.md` predates the suite. Follow
  the actual workflow and test files for the current checks. The frontend
  package has build and type-check scripts but no test script.
- The earlier reports predate the V-Nexus change in `8a754f9`. Its test checks
  selection, policy and connector configuration. It makes no live service call.
- The earlier memory test sets a one-second TTL but only checks the returned IDs.
  A new regression reproduced an expired row displacing an active one in
  `GET /api/memory/recent?limit=2`. The repair applies a UTC expiry condition
  before counting, pagination, ranking, duplicate lookup and snapshot creation.
  It leaves the database schema, API payloads and existing snapshots unchanged.
- The agent API constructs static system statuses in `_get_system_agents`.
  Use persisted workflow traces to substantiate claims of actual agent activity.
- `GitHubReviewTool.execute` in `jarvis/plugins/github_integration/tools.py`
  returns a deferred message with a success flag. There is no review operation
  behind that response.
- The live Windows test can select an existing Notepad window if its spawned
  process has no matching window. It was deselected before running pytest.
- The root settings object had no environment prefix, so a host variable named
  `OPENCODE`, `SERVER` or `MEMORY` was parsed as a nested settings payload and
  crashed startup. The fix and its regression tests are recorded in the
  [scoped configuration record](SCOPED_CONFIG_ENV_ISOLATION.md).

The [tracker](IMPLEMENTATION_TRACKER.md) records the active scope and follow-up.
