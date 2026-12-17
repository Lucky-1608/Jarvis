"""Select a small set of tools for the current request."""

from __future__ import annotations

import asyncio
import json
import re
from typing import TYPE_CHECKING

import structlog

from jarvis.config.settings import get_settings
from jarvis.providers.base import Message
from jarvis.tools.registry import ToolRegistry

if TYPE_CHECKING:
    from jarvis.router.ai_router import AIRouter

logger = structlog.get_logger(__name__)

MAX_CHAT_TOOLS = 4

# Common phrasing that does not match the tool's registered name.
TOOL_ALIASES = {
    "get_datetime": r"\b(?:what (?:time|day|date) is it|(?:current|local) (?:time|date)|"
                    r"today'?s date|what is the time|check the time)\b",
    "get_weather": r"\b(?:weather|forecast)\s+(?:in|for|today|tomorrow)\b",
    "system_info": r"\b(?:system (?:info|information|specs)|(?:cpu|ram|disk) (?:usage|space))\b",
    "check_system_health": r"\b(?:system health|health of (?:the|my) system)\b",
    "calculator": r"\b(?:calculate|compute)\b|\d\s*[-+*/]\s*\d",
    "web_search": r"\b(?:search (?:the )?(?:web|internet)|look up)\b",
    "read_file": (
        r"\b(?:read|show|summarize) (?:me )?(?:the |a |my )?file\b"
        r"|\bread (?:the )?\S+\.[a-z0-9]{1,8}\b"
    ),
    "list_files": r"\b(?:list|show) (?:the )?files\b",
    "fetch_url": r"\b(?:fetch|summarize|read) (?:this |the )?(?:https?://|web page|webpage)\b",
    "open_app": r"\b(?:open|launch) (?:the )?(?:app\b|spotify\b|chrome\b)",
    "schedule_reminder": r"\b(?:remind me|set a reminder)\b",
    "calendar_create_event": (
        r"\b(?:schedule|book|create) (?:\w+ ){0,3}(?:meeting|event|discussion)\b"
    ),
    "calendar_get_agenda": r"\b(?:my|today'?s|tomorrow'?s) (?:agenda|calendar|schedule)\b",
    "DocumentParserTool": (
        r"\b(?:analy[sz]e|extract|summarize)\b.+"
        r"\b(?:from|in|using) (?:the |a )?(?:report|document)\b"
    ),
    "v_nexus_api_call": r"\b(?:life\s*os|v[-_\s]?ne(?:xus|ux|xu)|vnexus)\b",
}

_TEXT_ONLY = re.compile(
    r"^(?:please\s+)?(?:say|reply|respond|repeat|translate|define|explain"
    r"|how (?:do|can|should) I)\b",
    re.IGNORECASE,
)
_ACTION_REQUEST = re.compile(
    r"\b(?:check|find|show|search|open|close|read|write|send|get|list|schedule|summarize|"
    r"calculate|analyze|fetch|look up|run|save|create|what(?:'s| is) (?:the|my))\b",
    re.IGNORECASE,
)
_WORKFLOW_REQUEST = re.compile(
    r"\b(?:compose|plan|build|create|start) (?:a |an |the )?workflow\b|"
    r"\bmulti[- ]step (?:plan|workflow|task)\b|"
    r"\b(?:then|followed by|afterwards?)\s+(?:analy[sz]e|check|compare|review|schedule|"
    r"send|summarize|verify|write)\b|"
    r"^(?:please\s+)?(?:delegate|investigate|discover|research|retry)\b|"
    r"\b(?:analy[sz]e|review|compare)\b.+\b(?:and (?:review|verify|compare|report)|"
    r"from (?:the |a )?(?:report|document))\b|"
    r"^(?:please\s+)?use\b.+\b(?:protocol|previous findings|saved research)\b",
    re.IGNORECASE | re.DOTALL,
)
_WORDS = re.compile(r"[^\W_]+", re.UNICODE)
_READ_VERB = re.compile(r"\b(?:check|read|show|get) (?:the |my |a )?")


class ToolSelector:
    def __init__(self, router: AIRouter, registry: ToolRegistry) -> None:
        self._router = router
        self._registry = registry
        self._settings = get_settings()
        self._max_tools = min(MAX_CHAT_TOOLS, max(1, self._settings.ai_tool_selector_max_tools))

    def needs_workflow(self, user_input: str, selected: list[str]) -> bool:
        if _TEXT_ONLY.match(user_input.lstrip()):
            return False
        return bool(
            len(selected) > self._max_tools
            or _WORKFLOW_REQUEST.search(user_input.lstrip())
            or (len(selected) > 1 and re.search(r"\b(?:and|also)\b", user_input, re.IGNORECASE))
        )

    async def select_tools(self, user_input: str) -> list[str]:
        """Match direct tool requests locally and disambiguate actions when configured."""
        text = user_input.strip()
        if _TEXT_ONLY.match(text):
            return []
        normalized = " " + " ".join(_WORDS.findall(text.lower())) + " "
        read_request = _READ_VERB.sub("read ", normalized)
        words = set(normalized.split())
        matches = []
        candidates = []
        for tool in self._registry.list_all():
            name_words = _WORDS.findall(tool.name.lower())
            phrase = " ".join(name_words)
            alias = TOOL_ALIASES.get(tool.name)
            read_phrase = _READ_VERB.sub("read ", phrase)
            if (
                f" {phrase} " in normalized
                or (read_phrase.startswith("read ") and f" {read_phrase} " in read_request)
                or (alias and re.search(alias, text, re.IGNORECASE))
            ):
                matches.append(tool.name)
            else:
                description = set(_WORDS.findall(tool.description[:160].lower()))
                score = sum(2 for word in name_words if word in words and len(word) > 2)
                score += sum(1 for word in description & words if len(word) > 3)
                if score:
                    candidates.append((score, tool))

        if matches:
            return matches
        if not candidates or not _ACTION_REQUEST.search(text):
            return []
        if not self._settings.ai_tool_selector_enabled:
            return []

        candidates.sort(key=lambda candidate: candidate[0], reverse=True)
        shortlist = {tool.name: tool.description[:100] for _, tool in candidates[:12]}
        try:
            return await asyncio.wait_for(
                self._llm_select(text, shortlist, self._max_tools),
                timeout=self._settings.ai_tool_selector_timeout,
            )
        except Exception as exc:
            logger.warning("tool_selector.failed", error_type=type(exc).__name__)
            return []

    async def _llm_select(self, text: str, shortlist: dict[str, str], limit: int) -> list[str]:
        prompt = (
            "Identify tools needed to carry out the user's request. "
            'Return JSON as {"tools": ["name"]}. Return {"tools": []} for ordinary conversation '
            f"and questions answerable from general knowledge. Choose at most {limit} tools "
            "from this list and include only directly relevant tools.\n"
            f"{json.dumps(shortlist, ensure_ascii=False)}"
        )
        response = await self._router.chat(
            [Message(role="system", content=prompt), Message(role="user", content=text)],
            provider=self._settings.ai_tool_selector_provider,
            model=self._settings.ai_tool_selector_model or None,
            response_format={"type": "json_object"},
            temperature=0.0,
            max_tokens=128,
        )
        content = response.content.strip().removeprefix("```json").removesuffix("```")
        selected = json.loads(content).get("tools", [])
        if not isinstance(selected, list):
            return []
        names = dict.fromkeys(
            name for name in selected if isinstance(name, str) and name in shortlist
        )
        return list(names)[:limit]
