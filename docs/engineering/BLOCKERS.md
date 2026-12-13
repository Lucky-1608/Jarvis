# Blockers

## Live GitHub review submission

- **Status:** `BLOCKED_EXTERNAL_DEPENDENCY`
- **Why:** Submitting a review on a real pull request needs `GITHUB_TOKEN` and a repository the token can review. This session did not call the live GitHub API.
- **What is verified without GitHub:** Input rejection, missing-token failure, mocked HTTP 200 success, mocked HTTP 422 failure, and high-risk policy classification in `tests/test_github_review_tool.py`.
- **Unblock:** Set `GITHUB_TOKEN` for a repository the operator owns, then run one `COMMENT` review against a test pull request and record the returned `html_url`.
