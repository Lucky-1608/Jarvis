# Test report

Scoped to the GitHub review repair. The Phase 19/20 suite totals in `JARVIS_TEST_REPORT.md` were not re-run in this session and are not restated here.

| Check | Command | Result |
|---|---|---|
| GitHub review tool | `.venv\Scripts\python.exe -m pytest tests/test_github_review_tool.py -q -p no:cacheprovider` | **5 passed** in 2.55s (2026-12-13). Pytest warned that `asyncio_default_fixture_loop_scope` is unset. |
| Ruff | `.venv\Scripts\ruff.exe check jarvis/plugins/github_integration/tools.py tests/test_github_review_tool.py` | **All checks passed.** `jarvis/security/policy.py` still has pre-existing line-length diagnostics outside this change. |

| Notion publisher | `.venv\Scripts\python.exe -m pytest tests/test_notion_markdown_publisher.py -q -p no:cacheprovider` | **5 passed** in 2.21s (2026-12-13). Same asyncio fixture warning. |
| Ruff (Notion) | `.venv\Scripts\ruff.exe check jarvis/plugins/markdown_publisher/tools.py tests/test_notion_markdown_publisher.py` | **All checks passed.** |
| Tool recount | Builtins plus 29 plugin `setup()` hooks, Graphify not started | **127 tools**: high 26, low 91, medium 9, prohibited 1. `PublishMarkdownTool` and `GitHubReviewTool` registered as `high`. |

Live GitHub and live Notion were not called. See `docs/engineering/BLOCKERS.md`.
