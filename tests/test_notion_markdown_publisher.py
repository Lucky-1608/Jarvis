"""PublishMarkdownTool must append Notion blocks or fail. No deferred success."""

from __future__ import annotations

import httpx
import pytest

from jarvis.plugins.markdown_publisher.tools import (
    PublishMarkdownTool,
    markdown_to_notion_blocks,
    normalize_notion_page_id,
)
from jarvis.security.policy import policy_engine
from jarvis.tools.base import RiskLevel

PAGE = "a1b2c3d4e5f6789012345678abcdef01"
PAGE_UUID = "a1b2c3d4-e5f6-7890-1234-5678abcdef01"


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text or str(payload)
        self.request = httpx.Request("PATCH", "https://api.notion.com/v1/blocks/x/children")

    def json(self) -> dict:
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            response = httpx.Response(self.status_code, text=self.text, request=self.request)
            raise httpx.HTTPStatusError("error", request=self.request, response=response)


class _FakeClient:
    calls: list[dict] = []
    status_code = 200
    error_text = '{"message":"unauthorized"}'

    def __init__(self, *args, **kwargs) -> None:
        self.timeout = kwargs.get("timeout")

    async def __aenter__(self) -> _FakeClient:
        return self

    async def __aexit__(self, *args) -> None:
        return None

    async def patch(
        self,
        url: str,
        headers: dict | None = None,
        json: dict | None = None,
    ) -> _FakeResponse:
        assert headers is not None
        assert headers["Authorization"] == "Bearer test-notion"
        assert headers["Notion-Version"] == "2022-06-28"
        assert PAGE_UUID in url
        assert "test-notion" not in url
        body = json or {}
        _FakeClient.calls.append({"url": url, "children": body.get("children", [])})
        if _FakeClient.status_code >= 400:
            return _FakeResponse(_FakeClient.status_code, {}, text=_FakeClient.error_text)
        children = body.get("children", [])
        results = [
            {"id": f"block-{len(_FakeClient.calls)}-{index}", "type": child["type"]}
            for index, child in enumerate(children)
        ]
        return _FakeResponse(200, {"results": results})


@pytest.fixture(autouse=True)
def _reset_client():
    _FakeClient.calls = []
    _FakeClient.status_code = 200
    yield
    _FakeClient.calls = []


def test_page_id_and_markdown_conversion():
    assert normalize_notion_page_id(PAGE) == PAGE_UUID
    url = f"https://www.notion.so/workspace/Notes-{PAGE}?v=1"
    assert normalize_notion_page_id(url) == PAGE_UUID
    assert normalize_notion_page_id("not-a-page") is None

    blocks = markdown_to_notion_blocks(
        "# Title\n\nHello\n- one\n1. two\n> quote\n```python\nprint(1)\n```\n"
    )
    kinds = [block["type"] for block in blocks]
    assert kinds == [
        "heading_1",
        "paragraph",
        "bulleted_list_item",
        "numbered_list_item",
        "quote",
        "code",
    ]
    assert blocks[-1]["code"]["language"] == "python"
    deep = markdown_to_notion_blocks("#### Deep")
    assert deep[0]["type"] == "heading_3"
    assert deep[0]["heading_3"]["rich_text"][0]["text"]["content"] == "Deep"
    long_line = "x" * 4500
    split = markdown_to_notion_blocks(long_line)
    pieces = split[0]["paragraph"]["rich_text"]
    assert len(pieces) == 3
    assert sum(len(piece["text"]["content"]) for piece in pieces) == 4500


@pytest.mark.asyncio
async def test_publish_rejects_missing_token_and_bad_input(monkeypatch):
    monkeypatch.delenv("NOTION_API_KEY", raising=False)
    tool = PublishMarkdownTool()
    missing = await tool.execute(content="Hello", page_id=PAGE)
    assert missing.success is False
    assert "NOTION_API_KEY" in (missing.error or "")
    assert "deferred" not in (missing.error or "").lower()

    monkeypatch.setenv("NOTION_API_KEY", "test-notion")
    bad_page = await tool.execute(content="Hello", page_id="notes")
    assert bad_page.success is False
    assert "page_id" in (bad_page.error or "")
    empty = await tool.execute(content="   \n\n", page_id=PAGE)
    assert empty.success is False
    assert "empty" in (empty.error or "").lower()


@pytest.mark.asyncio
async def test_publish_appends_blocks_and_batches(monkeypatch):
    monkeypatch.setenv("NOTION_API_KEY", "test-notion")
    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    content = "\n".join(f"line {index}" for index in range(101))
    result = await PublishMarkdownTool().execute(
        content=content,
        page_id=f"https://www.notion.so/Page-{PAGE}",
    )
    assert result.success is True
    assert result.output["page_id"] == PAGE_UUID
    assert result.output["block_count"] == 101
    assert len(result.output["block_ids"]) == 101
    assert [len(call["children"]) for call in _FakeClient.calls] == [100, 1]
    assert "test-notion" not in str(result.output)


@pytest.mark.asyncio
async def test_publish_returns_http_failure(monkeypatch):
    monkeypatch.setenv("NOTION_API_KEY", "test-notion")
    _FakeClient.status_code = 401
    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    result = await PublishMarkdownTool().execute(content="Hello", page_id=PAGE)
    assert result.success is False
    assert "HTTP 401" in (result.error or "")
    assert "test-notion" not in (result.error or "")


def test_publish_policy_is_high():
    tool = PublishMarkdownTool()
    assert tool.risk_level == RiskLevel.HIGH
    assert (
        policy_engine.classify_risk(tool, {"content": "Hello", "page_id": PAGE})
        == RiskLevel.HIGH
    )
