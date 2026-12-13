import os
import re
from typing import Any

import httpx
import structlog

from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult

logger = structlog.get_logger(__name__)

_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_REVIEW_EVENTS = ("COMMENT", "APPROVE", "REQUEST_CHANGES")
_BODY_REQUIRED_EVENTS = {"COMMENT", "REQUEST_CHANGES"}
_MAX_BODY_CHARS = 65536
_GITHUB_TIMEOUT_S = 20.0


def _github_token() -> str:
    return (os.getenv("GITHUB_TOKEN") or "").strip().strip('"').strip("'")


def _validate_repo(repo: str) -> str | None:
    cleaned = (repo or "").strip()
    if not _REPO_RE.fullmatch(cleaned) or ".." in cleaned:
        return None
    return cleaned


class GitHubPRTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="GitHubPRTool",
            description="Create a pull request on GitHub.",
            category=ToolCategory.CODE,
            dangerous=True,
            parameters=[
                ToolParameter(name="repo", type="string", description="e.g., owner/repo"),
                ToolParameter(name="title", type="string", description="PR Title"),
                ToolParameter(name="head", type="string", description="Branch containing changes"),
                ToolParameter(name="base", type="string", description="Branch to merge into"),
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        token = _github_token()
        if not token:
            return ToolResult(success=False, error="GITHUB_TOKEN environment variable not set.")

        repo = kwargs.get("repo")
        try:
            import requests

            headers = {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
            url = f"https://api.github.com/repos/{repo}/pulls"
            payload = {
                "title": kwargs.get("title"),
                "head": kwargs.get("head"),
                "base": kwargs.get("base"),
            }
            res = requests.post(url, json=payload, headers=headers, timeout=_GITHUB_TIMEOUT_S)
            if res.status_code == 201:
                return ToolResult(success=True, output={"pr_url": res.json().get("html_url")})
            return ToolResult(success=False, error=res.text[:500])
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class GitHubReviewTool(Tool):
    """Submit a real GitHub pull-request review. Never reports success without an API response."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="GitHubReviewTool",
            description=(
                "Submit a pull request review on GitHub: COMMENT, APPROVE, or REQUEST_CHANGES. "
                "Requires GITHUB_TOKEN. COMMENT and REQUEST_CHANGES require a review body."
            ),
            category=ToolCategory.CODE,
            risk_level=RiskLevel.HIGH,
            side_effects="write_external",
            idempotent=False,
            timeout_s=_GITHUB_TIMEOUT_S,
            source="plugin",
            parameters=[
                ToolParameter(
                    name="repo",
                    type="string",
                    description="Repository as owner/name, for example Lucky-1608/Jarvis.",
                ),
                ToolParameter(
                    name="pull_number",
                    type="integer",
                    description="Pull request number (1 or greater).",
                ),
                ToolParameter(
                    name="event",
                    type="string",
                    description="Review action.",
                    required=False,
                    default="COMMENT",
                    enum=list(_REVIEW_EVENTS),
                ),
                ToolParameter(
                    name="body",
                    type="string",
                    description="Review comment. Required for COMMENT and REQUEST_CHANGES.",
                    required=False,
                    default="",
                ),
            ],
        )

    async def execute(
        self,
        repo: str = "",
        pull_number: int | None = None,
        event: str = "COMMENT",
        body: str = "",
        **kwargs: Any,
    ) -> ToolResult:
        raw_event = event or kwargs.get("event") or "COMMENT"
        if isinstance(raw_event, str):
            raw_event = raw_event.strip().upper()
        raw_number = pull_number if pull_number is not None else kwargs.get("pull_number")
        raw_body = body if body is not None else kwargs.get("body", "")
        try:
            validated = self.metadata.validate_params(
                {
                    "repo": repo or kwargs.get("repo"),
                    "pull_number": raw_number,
                    "event": raw_event,
                    "body": raw_body,
                }
            )
        except ValueError as exc:
            return ToolResult(success=False, error=str(exc))

        owner_repo = _validate_repo(str(validated["repo"]))
        if owner_repo is None:
            return ToolResult(
                success=False,
                error=(
                    "Parameter 'repo' must be owner/name using letters, numbers, "
                    "dots, underscores, or hyphens."
                ),
            )

        number = int(validated["pull_number"])
        if number < 1:
            return ToolResult(success=False, error="Parameter 'pull_number' must be 1 or greater.")

        review_event = str(validated["event"]).upper()
        review_body = str(validated.get("body") or "").strip()
        if len(review_body) > _MAX_BODY_CHARS:
            return ToolResult(
                success=False,
                error=f"Parameter 'body' exceeds {_MAX_BODY_CHARS} characters.",
            )
        if review_event in _BODY_REQUIRED_EVENTS and not review_body:
            return ToolResult(
                success=False,
                error=f"Parameter 'body' is required when event is {review_event}.",
            )

        token = _github_token()
        if not token:
            return ToolResult(
                success=False,
                error="GITHUB_TOKEN environment variable is not set.",
            )

        url = f"https://api.github.com/repos/{owner_repo}/pulls/{number}/reviews"
        payload: dict[str, Any] = {"event": review_event}
        if review_body:
            payload["body"] = review_body
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        try:
            async with httpx.AsyncClient(timeout=_GITHUB_TIMEOUT_S) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:500]
            logger.error(
                "github_review.http_error",
                repo=owner_repo,
                pull_number=number,
                review_event=review_event,
                status_code=exc.response.status_code,
            )
            return ToolResult(
                success=False,
                error=f"GitHub review failed with HTTP {exc.response.status_code}: {detail}",
            )
        except Exception as exc:
            logger.error(
                "github_review.request_failed",
                repo=owner_repo,
                pull_number=number,
                review_event=review_event,
                error=str(exc),
            )
            return ToolResult(success=False, error=f"GitHub review request failed: {exc}")

        review_id = data.get("id") if isinstance(data, dict) else None
        html_url = data.get("html_url") if isinstance(data, dict) else None
        state = data.get("state") if isinstance(data, dict) else None
        if review_id is None or not html_url:
            return ToolResult(
                success=False,
                error="GitHub accepted the request but did not return a review id and URL.",
            )

        logger.info(
            "github_review.submitted",
            repo=owner_repo,
            pull_number=number,
            review_event=review_event,
            review_id=review_id,
        )
        return ToolResult(
            success=True,
            output={
                "review_id": review_id,
                "html_url": html_url,
                "state": state,
                "repo": owner_repo,
                "pull_number": number,
                "event": review_event,
            },
            untrusted_data=False,
        )
