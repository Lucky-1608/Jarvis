# Integration contracts

Scoped to the GitHub pull-request review repair. Other connectors stay documented in `JARVIS_TOOL_INVENTORY.md` and `jarvis/plugins/`.

## GitHub pull request review

| Item | Contract |
|---|---|
| Tool | `GitHubReviewTool` in `jarvis/plugins/github_integration/tools.py` |
| Endpoint | `POST https://api.github.com/repos/{owner}/{repo}/pulls/{pull_number}/reviews` |
| Auth | `Authorization: Bearer ${GITHUB_TOKEN}` plus `Accept: application/vnd.github+json` and `X-GitHub-Api-Version: 2022-11-28` |
| Body | `event`: `COMMENT`, `APPROVE`, or `REQUEST_CHANGES`. `body` is required for `COMMENT` and `REQUEST_CHANGES`. |
| Repo | `owner/name` only. URLs, extra slashes, and `..` are rejected before any request. |
| Success | HTTP 2xx JSON containing `id` and `html_url`. The tool returns those fields plus `state`, `repo`, `pull_number`, and `event`. |
| Failure | Missing token, invalid input, transport error, or HTTP error returns `success: false`. The token is not written into the error or the log. |
| Risk | Metadata and `PolicyEngine` classify the tool as `high` (`write_external`, not idempotent). |
| Timeout | 20 seconds. |

`GitHubPRTool` still creates a pull request with `POST /repos/{owner}/{repo}/pulls` and now sends the same timeout. It was not rewritten in this repair.
