# Blockers and follow-up

## Dependencies for live verification

| Area | Status | Evidence needed to close |
| --- | --- | --- |
| Windows input | BLOCKED_EXTERNAL_DEPENDENCY | A controlled desktop session and an isolated target. Confirm actual Unicode content and that no other window received input. |
| PostgreSQL and pgvector | BLOCKED_EXTERNAL_DEPENDENCY | Run the expiry, duplicate-save and snapshot cases against a disposable configured database with UTC-aware timestamps. Only SQL compilation and SQLite behavior were checked here. |
| Live models and V-Nexus | BLOCKED_EXTERNAL_DEPENDENCY | Authorized test endpoints and configuration. Verify response identity, method behavior, rate limits and readback without recording credentials. |
| Messaging | BLOCKED_EXTERNAL_DEPENDENCY | Authorized bridge sessions, explicit delivery target and independent receipt confirmation. |
| Live GitHub review submission | BLOCKED_EXTERNAL_DEPENDENCY | `GITHUB_TOKEN` is present locally, but no operator-designated test pull request was reviewed. Verified offline via `tests/test_github_review_tool.py`. |
| Live Notion markdown append | BLOCKED_EXTERNAL_DEPENDENCY | `NOTION_API_KEY` is unset or still the placeholder. Verified offline via `tests/test_notion_markdown_publisher.py`. |
| Native apps, audio, graphics and container | IMPLEMENTED_NOT_VERIFIED | Exercise Tauri, mobile, microphone and iGPU behavior on the target machine. Verify the backend container separately. No conclusion about hardware availability was drawn. |

## Engineering follow-up

1. Resolve snapshot retention semantics. The live query fix excludes entries
   already expired at capture time. Snapshots taken while a memory was active
   omit its expiry. Test restore after expiry and preserve compatibility with
   historical payloads.
2. Reconcile the three name collisions in the [tool inventory](TOOL_INVENTORY.md).
   Check callers and parameter aliases before changing either registration.
3. Separate static system-agent listings from observed activity. (`GitHubReviewTool`
   and `PublishMarkdownTool` have now been repaired with real HTTP implementations;
   live account verification remains tracked above.)
4. Triage the full Ruff report per module. The targeted CI gate passed.
   Check the Vite chunk warning with a browser performance trace before
   changing bundle boundaries.
5. Live LLM tool-loop execution for every specialist role requires an authorized
   model provider. Deterministic workflows are executable now; provider-backed
   synthesis remains blocked by credentials and must not be reported as verified.

The Windows pytest directory failure was resolved using a fresh base directory.
The [test report](TEST_REPORT.md) includes the exact selection.
