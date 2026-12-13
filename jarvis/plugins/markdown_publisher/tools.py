"""Publish markdown to a Notion page by appending real block children."""

from __future__ import annotations

import os
import re
from typing import Any

import httpx
import structlog

from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult

logger = structlog.get_logger(__name__)

_NOTION_VERSION = "2022-06-28"
_NOTION_TIMEOUT_S = 20.0
_RICH_TEXT_LIMIT = 2000
_CHILDREN_BATCH = 100
_MAX_CONTENT_CHARS = 200_000
_PAGE_ID_RE = re.compile(r"([0-9a-fA-F]{32})$")
_NUMBERED_RE = re.compile(r"^\d+\.\s+")
_CODE_LANGUAGES = {
    "plain text",
    "python",
    "javascript",
    "typescript",
    "json",
    "bash",
    "shell",
    "markdown",
    "sql",
    "html",
    "css",
    "go",
    "rust",
    "java",
    "c",
    "c++",
}


def _notion_token() -> str:
    return (os.getenv("NOTION_API_KEY") or "").strip().strip('"').strip("'")


def normalize_notion_page_id(raw: str) -> str | None:
    """Accept a Notion page UUID or a notion.so URL and return a dashed UUID."""
    text = (raw or "").strip()
    if not text:
        return None
    if "notion.so" in text or text.startswith("http://") or text.startswith("https://"):
        text = text.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    compact = text.replace("-", "")
    match = _PAGE_ID_RE.search(compact)
    if match is None:
        return None
    hex_id = match.group(1).lower()
    return (
        f"{hex_id[0:8]}-{hex_id[8:12]}-{hex_id[12:16]}-"
        f"{hex_id[16:20]}-{hex_id[20:32]}"
    )


def _rich_text(content: str) -> list[dict[str, Any]]:
    cleaned = content.replace("\x00", "")
    pieces = [
        {"type": "text", "text": {"content": cleaned[index:index + _RICH_TEXT_LIMIT]}}
        for index in range(0, len(cleaned), _RICH_TEXT_LIMIT)
    ]
    return pieces or [{"type": "text", "text": {"content": ""}}]


def _text_block(block_type: str, content: str, *, language: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"rich_text": _rich_text(content)}
    if language is not None:
        payload["language"] = language
    return {"object": "block", "type": block_type, block_type: payload}


def markdown_to_notion_blocks(content: str) -> list[dict[str, Any]]:
    """Convert a practical markdown subset into Notion block children."""
    blocks: list[dict[str, Any]] = []
    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("```"):
            language = line[3:].strip().lower() or "plain text"
            if language not in _CODE_LANGUAGES:
                language = "plain text"
            code_lines: list[str] = []
            index += 1
            while index < len(lines) and not lines[index].startswith("```"):
                code_lines.append(lines[index])
                index += 1
            code = "\n".join(code_lines)
            if code:
                for offset in range(0, len(code), _RICH_TEXT_LIMIT):
                    blocks.append(
                        _text_block(
                            "code",
                            code[offset:offset + _RICH_TEXT_LIMIT],
                            language=language,
                        )
                    )
            index += 1
            continue

        stripped = line.strip()
        if not stripped:
            index += 1
            continue
        if stripped.startswith("#### "):
            blocks.append(_text_block("heading_3", stripped[5:].strip()))
        elif stripped.startswith("### "):
            blocks.append(_text_block("heading_3", stripped[4:].strip()))
        elif stripped.startswith("## "):
            blocks.append(_text_block("heading_2", stripped[3:].strip()))
        elif stripped.startswith("# "):
            blocks.append(_text_block("heading_1", stripped[2:].strip()))
        elif stripped.startswith(("- ", "* ")):
            blocks.append(_text_block("bulleted_list_item", stripped[2:].strip()))
        elif stripped.startswith("> "):
            blocks.append(_text_block("quote", stripped[2:].strip()))
        elif _NUMBERED_RE.match(stripped):
            item = _NUMBERED_RE.sub("", stripped, count=1).strip()
            blocks.append(_text_block("numbered_list_item", item))
        else:
            blocks.append(_text_block("paragraph", stripped))
        index += 1
    return [block for block in blocks if _block_has_text(block)]


def _block_has_text(block: dict[str, Any]) -> bool:
    body = block.get(block.get("type", ""), {})
    rich = body.get("rich_text", []) if isinstance(body, dict) else []
    return any(piece.get("text", {}).get("content") for piece in rich)


class PublishMarkdownTool(Tool):
    """Append markdown to a Notion page. Never reports success without block ids."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="PublishMarkdownTool",
            description=(
                "Append markdown to a Notion page as block children. Supports headings, "
                "paragraphs, bullets, numbered lists, quotes, and fenced code. "
                "Requires NOTION_API_KEY and a page the integration can edit."
            ),
            category=ToolCategory.FILE,
            risk_level=RiskLevel.HIGH,
            side_effects="write_external",
            idempotent=False,
            timeout_s=_NOTION_TIMEOUT_S,
            source="plugin",
            parameters=[
                ToolParameter(
                    name="content",
                    type="string",
                    description="Markdown to append. Inline marks are kept as plain text.",
                ),
                ToolParameter(
                    name="page_id",
                    type="string",
                    description="Notion page UUID or notion.so URL.",
                ),
            ],
        )

    async def execute(
        self,
        content: str = "",
        page_id: str = "",
        **kwargs: Any,
    ) -> ToolResult:
        raw_content = content if content else kwargs.get("content", "")
        raw_page = page_id or kwargs.get("page_id", "")
        try:
            validated = self.metadata.validate_params(
                {"content": raw_content, "page_id": raw_page}
            )
        except ValueError as exc:
            return ToolResult(success=False, error=str(exc))

        markdown = str(validated["content"])
        if len(markdown) > _MAX_CONTENT_CHARS:
            return ToolResult(
                success=False,
                error=f"Parameter 'content' exceeds {_MAX_CONTENT_CHARS} characters.",
            )
        page_uuid = normalize_notion_page_id(str(validated["page_id"]))
        if page_uuid is None:
            return ToolResult(
                success=False,
                error="Parameter 'page_id' must be a Notion page UUID or notion.so URL.",
            )
        blocks = markdown_to_notion_blocks(markdown)
        if not blocks:
            return ToolResult(success=False, error="Markdown content is empty.")

        token = _notion_token()
        if not token:
            return ToolResult(
                success=False,
                error="NOTION_API_KEY environment variable is not set.",
            )

        url = f"https://api.notion.com/v1/blocks/{page_uuid}/children"
        headers = {
            "Authorization": f"Bearer {token}",
            "Notion-Version": _NOTION_VERSION,
            "Content-Type": "application/json",
        }
        appended: list[str] = []
        try:
            async with httpx.AsyncClient(timeout=_NOTION_TIMEOUT_S) as client:
                for start in range(0, len(blocks), _CHILDREN_BATCH):
                    batch = blocks[start:start + _CHILDREN_BATCH]
                    response = await client.patch(url, headers=headers, json={"children": batch})
                    response.raise_for_status()
                    data = response.json()
                    results = data.get("results") if isinstance(data, dict) else None
                    if not isinstance(results, list) or len(results) != len(batch):
                        return ToolResult(
                            success=False,
                            error=(
                                "Notion accepted the request but did not return "
                                "one block id per appended block."
                            ),
                            metadata={"appended_block_ids": appended},
                        )
                    for item in results:
                        block_id = item.get("id") if isinstance(item, dict) else None
                        if not block_id:
                            return ToolResult(
                                success=False,
                                error="Notion response omitted a block id.",
                                metadata={"appended_block_ids": appended},
                            )
                        appended.append(str(block_id))
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:500]
            logger.error(
                "notion_publish.http_error",
                page_id=page_uuid,
                status_code=exc.response.status_code,
                appended_count=len(appended),
            )
            return ToolResult(
                success=False,
                error=f"Notion append failed with HTTP {exc.response.status_code}: {detail}",
                metadata={"appended_block_ids": appended},
            )
        except Exception as exc:
            logger.error(
                "notion_publish.request_failed",
                page_id=page_uuid,
                error=str(exc),
                appended_count=len(appended),
            )
            return ToolResult(
                success=False,
                error=f"Notion append request failed: {exc}",
                metadata={"appended_block_ids": appended},
            )

        logger.info(
            "notion_publish.appended",
            page_id=page_uuid,
            block_count=len(appended),
        )
        return ToolResult(
            success=True,
            output={
                "page_id": page_uuid,
                "block_ids": appended,
                "block_count": len(appended),
            },
            untrusted_data=False,
        )
