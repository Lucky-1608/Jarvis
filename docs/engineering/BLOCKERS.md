# Blockers

## Live GitHub review submission

- **Status:** `BLOCKED_EXTERNAL_DEPENDENCY`
- **Why:** A `GITHUB_TOKEN` is present in the local environment. No operator-designated test pull request was available, so this session did not submit a live review.
- **What is verified without GitHub:** Input rejection, missing-token failure, mocked HTTP 200 success, mocked HTTP 422 failure, and high-risk policy classification in `tests/test_github_review_tool.py`.
- **Unblock:** Name a test pull request the operator owns, run one `COMMENT` review, and record the returned `html_url`.

## Live Notion markdown append

- **Status:** `BLOCKED_EXTERNAL_DEPENDENCY`
- **Why:** `NOTION_API_KEY` is unset or still the example placeholder. This session did not call the Notion API.
- **What is verified without Notion:** Page id parsing, markdown-to-block conversion, missing-key failure, mocked two-batch append of 101 blocks, mocked HTTP 401 failure, and high-risk policy classification in `tests/test_notion_markdown_publisher.py`.
- **Unblock:** Set `NOTION_API_KEY` for an integration that can edit a test page, append one short markdown note, and record the returned block ids.
