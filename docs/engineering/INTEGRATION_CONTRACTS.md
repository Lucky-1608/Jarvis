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

## Notion markdown append

| Item | Contract |
|---|---|
| Tool | `PublishMarkdownTool` in `jarvis/plugins/markdown_publisher/tools.py` |
| Endpoint | `PATCH https://api.notion.com/v1/blocks/{page_id}/children` |
| Auth | `Authorization: Bearer ${NOTION_API_KEY}` and `Notion-Version: 2022-06-28` |
| Page id | Dashed UUID, 32 hex characters, or a `notion.so` URL whose last 32 hex digits are the page id. |
| Blocks | Headings 1–3 (`####` maps to heading 3), paragraphs, bullets, numbered items, quotes, and fenced code. Inline marks stay plain text. Code languages outside the supported set become `plain text`. Rich text is split at 2000 characters. Children are sent in batches of 100. |
| Success | Each response `results` list has one id per block in that batch. The tool returns `page_id`, `block_ids`, and `block_count`. |
| Failure | Missing key, invalid page id, empty markdown, transport error, HTTP error, or a short result list returns `success: false`. The key is not written into the error or the log. A partial batch keeps already returned ids in `metadata.appended_block_ids`. |
| Risk | Metadata and `PolicyEngine` classify the tool as `high` (`write_external`, not idempotent). |
| Timeout | 20 seconds. |
