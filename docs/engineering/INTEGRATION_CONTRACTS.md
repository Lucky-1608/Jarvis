# Integration contracts

| Boundary | Runtime configuration and behavior | Evidence and remaining work |
| --- | --- | --- |
| Database | `jarvis/database/core.py` reads `JARVIS_DATABASE_URL` or `DATABASE_URL`, normalizes PostgreSQL URLs and configures asyncpg. | Tests used SQLite and migrations in temporary databases. Check hosted PostgreSQL, pgvector and time-zone handling separately. |
| Providers | `jarvis/router/ai_router.py` dispatches through existing provider adapters. Preserve provider capability checks, usage limits and stream state. | Gateway tests use controlled HTTP transports. They cover parsing, fallback and context limits. No live provider identity or throughput was validated. |
| V-Nexus / LifeOS | `v_nexus_api_call` uses `VNEXUS_BASE_URL` and `VNEXUS_PAT` with `LIFEOS_*` aliases. Requests target `/api/v1/{resource}` with bearer auth and a 15-second timeout. | Selector, GET vs write policy and configured status were tested. Live accounts and remote persistence remain unverified. |
| Telegram reminders | Private owner updates reach `/api/telegram/reminders` with the reminder bridge header. The worker persists claims and sends through `/reminders/deliver`. | Restart and delivery tests use a local test bridge. A provider acknowledgement alone leaves the outcome unknown. |
| WhatsApp and Telegram chat | The server lifespan starts separate Node entry points under their bridge directories when present. | In-process channel tests exercise principal propagation. No external delivery was attempted. |
| Desktop and voice | Desktop control uses the native engine and scheduler. The wake-word listener is opt-in. | Scheduler and state-machine tests passed. Hardware, focus, OS input and microphone behavior require separate sessions. |
| Jarvis web app | React, TypeScript and Vite use the API client in `jarvis/frontend/src/lib/api.ts`. Tauri and Capacitor use separate packaging flows. | Type-check and production build passed. Browser interaction, Tauri, mobile and iGPU performance remain unverified. |

No VAS.AI runtime linkage was added. Store local credentials outside tracked
files. Exercise external writes only on authorized accounts and retain
independent readback when claiming delivery.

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

`GitHubPRTool` still creates a pull request with `POST /repos/{owner}/{repo}/pulls` and sends the same timeout.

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
