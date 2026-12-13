"""Workspace-jailed document parser supporting CSV, TXT, Markdown, JSON, and PDF."""

from __future__ import annotations

import csv
import json
from typing import Any

from jarvis.security.files import MAX_READ_BYTES, allowed_file_path
from jarvis.tools.base import RiskLevel, Tool, ToolCategory, ToolMetadata, ToolParameter, ToolResult


class DocumentParserTool(Tool):
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="DocumentParserTool",
            description=(
                "Extract structured text or rows from authorized workspace CSV, TXT, MD, "
                "JSON, or PDF files."
            ),
            category=ToolCategory.FILE,
            risk_level=RiskLevel.LOW,
            side_effects="none",
            parameters=[
                ToolParameter(
                    name="file_path",
                    type="string",
                    description="Path to file inside authorized workspace",
                )
            ],
        )

    async def execute(self, **kwargs: Any) -> ToolResult:
        raw_path = kwargs.get("file_path")
        if not raw_path:
            return ToolResult(success=False, error="file_path is required")
        try:
            path = allowed_file_path(str(raw_path))
            if not path.is_file():
                return ToolResult(success=False, error=f"File not found: {raw_path}")
            if path.stat().st_size > MAX_READ_BYTES * 5:
                return ToolResult(success=False, error="File exceeds 5 MiB parse limit")

            suffix = path.suffix.lower()
            if suffix == ".csv":
                with open(path, newline="", encoding="utf-8", errors="replace") as f:
                    rows = list(csv.reader(f))
                return ToolResult(
                    success=True,
                    output={
                        "format": "csv",
                        "row_count": len(rows),
                        "headers": rows[0] if rows else [],
                        "preview": rows[:25],
                    },
                )
            if suffix in (".txt", ".md", ".log"):
                text = path.read_text(encoding="utf-8", errors="replace")
                return ToolResult(
                    success=True,
                    output={"format": suffix.lstrip("."), "text": text[:10000], "chars": len(text)},
                )
            if suffix == ".json":
                data = json.loads(path.read_text(encoding="utf-8"))
                return ToolResult(success=True, output={"format": "json", "data": data})
            if suffix == ".pdf":
                try:
                    import pypdf  # type: ignore[import-not-found]

                    reader = pypdf.PdfReader(str(path))
                    pages = [page.extract_text() or "" for page in reader.pages[:20]]
                    return ToolResult(
                        success=True,
                        output={
                            "format": "pdf",
                            "page_count": len(reader.pages),
                            "text": "\n\n".join(pages)[:15000],
                        },
                    )
                except ImportError:
                    return ToolResult(
                        success=False,
                        error=(
                            "PDF extraction requires 'pypdf' to be installed in this environment."
                        ),
                    )
            return ToolResult(success=False, error=f"Unsupported file type: {suffix}")
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))
