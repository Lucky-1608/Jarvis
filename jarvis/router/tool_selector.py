"""
Jarvis OS - Intelligent Tool Selector
Pre-filters available tools based on user intent to save context window tokens
and reduce LLM hallucinations.
"""
from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING

import structlog

from jarvis.config.settings import get_settings
from jarvis.providers.base import Message
from jarvis.tools.base import ToolCategory
from jarvis.tools.registry import ToolRegistry

if TYPE_CHECKING:
    from jarvis.router.ai_router import AIRouter

logger = structlog.get_logger(__name__)

# Tools that should ALWAYS be included regardless of classification
ALWAYS_INCLUDE = frozenset({
    "web_search",
    "calculator",
    "get_datetime",
})

# Quick keyword -> category heuristic for timeout/error fallback
KEYWORD_CATEGORIES: dict[str, set[ToolCategory]] = {
    "email": {ToolCategory.COMMUNICATION},
    "gmail": {ToolCategory.COMMUNICATION},
    "send": {ToolCategory.COMMUNICATION},
    "calendar": {ToolCategory.COMMUNICATION, ToolCategory.CUSTOM},
    "search": {ToolCategory.WEB, ToolCategory.RESEARCH},
    "browse": {ToolCategory.BROWSER, ToolCategory.WEB},
    "open": {ToolCategory.SYSTEM, ToolCategory.BROWSER},
    "file": {ToolCategory.FILE, ToolCategory.SYSTEM},
    "code": {ToolCategory.CODE, ToolCategory.DEVOPS},
    "github": {ToolCategory.CODE, ToolCategory.DEVOPS},
    "docker": {ToolCategory.DEVOPS},
    "screenshot": {ToolCategory.DESKTOP},
    "screen": {ToolCategory.DESKTOP},
    "click": {ToolCategory.DESKTOP},
    "keyboard": {ToolCategory.DESKTOP},
    "image": {ToolCategory.CUSTOM},
    "memory": {ToolCategory.MEMORY},
    "remember": {ToolCategory.MEMORY},
    "scan": {ToolCategory.DEVOPS, ToolCategory.SYSTEM},
    "database": {ToolCategory.DEVOPS},
    "sql": {ToolCategory.DEVOPS},
}


class ToolSelector:
    def __init__(self, router: AIRouter, registry: ToolRegistry) -> None:
        self._router = router
        self._registry = registry
        settings = get_settings()
        self._selector_provider = settings.ai_tool_selector_provider
        self._selector_model = settings.ai_tool_selector_model or None
        self._timeout = settings.ai_tool_selector_timeout
        self._max_tools = settings.ai_tool_selector_max_tools

    async def select_tools(self, user_input: str) -> list[str]:
        """
        Use a lightweight LLM request to classify which tools are needed.
        Falls back to keyword heuristic on timeout or error.
        """
        try:
            selected = await asyncio.wait_for(
                self._llm_select(user_input),
                timeout=self._timeout,
            )
            # Always include core tools while strictly honoring _max_tools
            for name in ALWAYS_INCLUDE:
                if name not in selected and self._registry.get(name):
                    selected.append(name)
            if len(selected) > self._max_tools:
                selected = selected[: self._max_tools]
            logger.info(
                "tool_selector.success",
                input_preview=user_input[:30],
                selected_count=len(selected),
                method="llm",
            )
            return selected
        except asyncio.TimeoutError:
            logger.warning("tool_selector.timeout", timeout=self._timeout)
            return self._heuristic_select(user_input)
        except Exception as e:
            logger.warning("tool_selector.failed", error=str(e))
            return self._heuristic_select(user_input)

    async def _llm_select(self, user_input: str) -> list[str]:
        """LLM-based tool selection using a dedicated fast provider."""
        catalog = self._registry.get_compact_catalog()

        system_prompt = (
            "You are a tool classifier. Given a user request and a tool catalog, "
            "output ONLY a JSON object listing the tool names needed.\n"
            'Format: {"tools": ["tool_name1", "tool_name2"]}\n'
            "Rules:\n"
            "- Select 3-15 tools max. Be precise, not generous.\n"
            "- Only select tools that are directly relevant.\n\n"
            f"TOOL CATALOG:\n{catalog}"
        )

        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_input),
        ]

        response = await self._router.chat(
            messages,
            provider=self._selector_provider,
            model=self._selector_model,
            response_format={"type": "json_object"},
            temperature=0.0,
            max_tokens=256,
        )

        content = response.content or ""
        content = content.replace("```json", "").replace("```", "").strip()
        data = json.loads(content)
        selected_tools = data.get("tools", [])

        if not isinstance(selected_tools, list):
            selected_tools = []

        # Validate tool names actually exist in registry
        return [str(t) for t in selected_tools if self._registry.get(str(t))]

    def _heuristic_select(self, user_input: str) -> list[str]:
        """Fast keyword-based fallback when LLM fails or times out."""
        input_lower = user_input.lower()
        matched_categories: set[ToolCategory] = set()

        for keyword, categories in KEYWORD_CATEGORIES.items():
            if keyword in input_lower:
                matched_categories.update(categories)

        # Sensible defaults if no keywords match
        if not matched_categories:
            matched_categories = {ToolCategory.SYSTEM, ToolCategory.WEB}

        selected = []
        for tool in self._registry.list_all():
            if tool.category in matched_categories:
                selected.append(tool.name)

        for name in ALWAYS_INCLUDE:
            if name not in selected and self._registry.get(name):
                selected.append(name)

        if len(selected) > self._max_tools:
            selected = selected[:self._max_tools]

        logger.info(
            "tool_selector.success",
            input_preview=user_input[:30],
            selected_count=len(selected),
            method="heuristic",
            categories=[c.value for c in matched_categories],
        )
        return selected
