"""GitHubReviewTool must call GitHub or fail. It must not report a fake success."""

from __future__ import annotations

import httpx
import pytest

from jarvis.plugins.github_integration.tools import GitHubReviewTool
from jarvis.security.policy import policy_engine
from jarvis.tools.base import RiskLevel


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text or str(payload)
        self.request = httpx.Request("POST", "https://api.github.com/repos/acme/app/pulls/4/reviews")

    def json(self) -> dict:
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            response = httpx.Response(self.status_code, text=self.text, request=self.request)
            raise httpx.HTTPStatusError("error", request=self.request, response=response)


class _FakeClient:
    posts: list[dict] = []
    response: _FakeResponse

    def __init__(self, *args, **kwargs) -> None:
        self.timeout = kwargs.get("timeout")

    async def __aenter__(self) -> _FakeClient:
        return self

    async def __aexit__(self, *args) -> None:
        return None

    async def post(
        self,
        url: str,
        headers: dict | None = None,
        json: dict | None = None,
    ) -> _FakeResponse:
        _FakeClient.posts.append({"url": url, "headers": headers or {}, "json": json or {}})
        assert headers is not None
        assert headers["Authorization"] == "Bearer test-token"
        assert "test-token" not in url
        return _FakeClient.response


@pytest.fixture(autouse=True)
def _clear_posts():
    _FakeClient.posts = []
    yield
    _FakeClient.posts = []


@pytest.mark.asyncio
async def test_review_rejects_missing_token(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    result = await GitHubReviewTool().execute(
        repo="acme/app", pull_number=4, event="COMMENT", body="Looks good."
    )
    assert result.success is False
    assert "GITHUB_TOKEN" in (result.error or "")
    assert "deferred" not in (result.error or "").lower()


@pytest.mark.asyncio
async def test_review_rejects_invalid_input_before_network(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    tool = GitHubReviewTool()
    bad_repo = await tool.execute(repo="https://github.com/acme/app", pull_number=4, body="x")
    assert bad_repo.success is False
    assert "owner/name" in (bad_repo.error or "")

    missing_body = await tool.execute(
        repo="acme/app", pull_number=4, event="REQUEST_CHANGES", body="  "
    )
    assert missing_body.success is False
    assert "body" in (missing_body.error or "")

    bad_number = await tool.execute(repo="acme/app", pull_number=0, event="APPROVE")
    assert bad_number.success is False
    assert "pull_number" in (bad_number.error or "")


@pytest.mark.asyncio
async def test_review_posts_to_github_and_returns_review_url(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    _FakeClient.response = _FakeResponse(
        200,
        {
            "id": 99,
            "html_url": "https://github.com/acme/app/pull/4#pullrequestreview-99",
            "state": "COMMENTED",
        },
    )
    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)

    result = await GitHubReviewTool().execute(
        repo="acme/app", pull_number="4", event="approve", body=""
    )

    assert result.success is True
    assert result.output["review_id"] == 99
    assert result.output["html_url"].endswith("pullrequestreview-99")
    assert result.output["event"] == "APPROVE"
    assert _FakeClient.posts[0]["url"] == "https://api.github.com/repos/acme/app/pulls/4/reviews"
    assert _FakeClient.posts[0]["json"] == {"event": "APPROVE"}
    assert "test-token" not in str(result.output)


@pytest.mark.asyncio
async def test_review_returns_http_failure(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    _FakeClient.response = _FakeResponse(422, {}, text='{"message":"Validation Failed"}')
    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)

    result = await GitHubReviewTool().execute(
        repo="acme/app", pull_number=4, event="COMMENT", body="Please split this."
    )
    assert result.success is False
    assert "HTTP 422" in (result.error or "")
    assert "test-token" not in (result.error or "")


def test_review_policy_is_high():
    tool = GitHubReviewTool()
    assert tool.risk_level == RiskLevel.HIGH
    assert (
        policy_engine.classify_risk(
            tool, {"repo": "acme/app", "pull_number": 4, "event": "COMMENT"}
        )
        == RiskLevel.HIGH
    )
