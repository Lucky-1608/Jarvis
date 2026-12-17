"""
Jarvis OS — Portable SKILL.md Registry (agentskills.io compatible).

Scans configured skill roots for `<skill-name>/SKILL.md` bundles, parses YAML
frontmatter without requiring third-party YAML packages, and exposes progressive
disclosure (metadata-only listing vs full instruction loading).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

_FRONTMATTER_RE = re.compile(r"\A---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n(.*))?\Z", re.DOTALL)


@dataclass(frozen=True)
class SkillDefinition:
    """Parsed metadata and lazy body reference for an agentskills.io SKILL.md."""

    name: str
    description: str
    path: Path
    source_root: Path
    allowed_tools: tuple[str, ...] = ()
    compatibility: str = ""
    license: str = ""
    metadata: dict[str, str] = field(default_factory=dict)

    def load_instructions(self) -> str:
        """Read and return the markdown instruction body (excluding frontmatter)."""
        raw = self.path.read_text(encoding="utf-8")
        _, body = _split_frontmatter(raw)
        return body.strip()

    def to_dict(self, include_body: bool = False) -> dict[str, Any]:
        """Serialize skill metadata for API/CLI/agent inspection."""
        data: dict[str, Any] = {
            "name": self.name,
            "description": self.description,
            "path": str(self.path),
            "source_root": str(self.source_root),
            "allowed_tools": list(self.allowed_tools),
            "compatibility": self.compatibility,
            "license": self.license,
            "metadata": dict(self.metadata),
        }
        if include_body:
            data["instructions"] = self.load_instructions()
        return data


def _split_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
    """Extract simple YAML-style key/value frontmatter and markdown body."""
    match = _FRONTMATTER_RE.match(raw)
    if not match:
        return {}, raw
    header, body = match.group(1), match.group(2) or ""
    parsed: dict[str, Any] = {}
    current_nested: dict[str, str] | None = None

    for raw_line in header.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        if raw_line.startswith((" ", "\t")) and current_nested is not None:
            stripped = raw_line.strip()
            if ":" in stripped:
                sub_k, sub_v = stripped.split(":", 1)
                current_nested[sub_k.strip()] = _unquote(sub_v.strip())
            continue
        current_nested = None
        if ":" not in raw_line:
            continue
        key, val = raw_line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if not val:
            nested: dict[str, str] = {}
            parsed[key] = nested
            current_nested = nested
        else:
            parsed[key] = _unquote(val)
    return parsed, body


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _parse_allowed_tools(raw_val: Any) -> tuple[str, ...]:
    if not raw_val:
        return ()
    if isinstance(raw_val, str):
        parts = [p.strip() for p in re.split(r"[\s,]+", raw_val) if p.strip()]
        return tuple(parts)
    if isinstance(raw_val, (list, tuple)):
        return tuple(str(p).strip() for p in raw_val if str(p).strip())
    return ()


def default_skill_roots(workspace_root: Path | None = None) -> list[Path]:
    """Return skill discovery roots in lowest-to-highest precedence order."""
    home = Path.home()
    ws = workspace_root or Path.cwd()
    roots = [
        home / ".agents" / "skills",
        home / ".jarvis" / "skills",
        ws / ".agents" / "skills",
        ws / "skills",
    ]
    extra = os.environ.get("JARVIS_SKILLS_DIRS", "").strip()
    if extra:
        for item in extra.split(os.pathsep):
            item = item.strip()
            if item:
                roots.append(Path(item))
    return roots


class SkillRegistry:
    """Discovers and indexes agentskills.io SKILL.md bundles."""

    def __init__(self, roots: list[Path] | None = None) -> None:
        self._roots = roots
        self._skills: dict[str, SkillDefinition] = {}

    @property
    def roots(self) -> list[Path]:
        return self._roots if self._roots is not None else default_skill_roots()

    def discover(self, roots: list[Path] | None = None) -> dict[str, SkillDefinition]:
        """Scan skill roots and index valid SKILL.md definitions."""
        discovered: dict[str, SkillDefinition] = {}
        scan_roots = roots if roots is not None else self.roots
        for root in scan_roots:
            if not root.is_dir():
                continue
            for entry in sorted(root.iterdir()):
                if not entry.is_dir():
                    continue
                skill_file = entry / "SKILL.md"
                if not skill_file.is_file():
                    continue
                skill = self._parse_skill_file(skill_file, root)
                if skill is not None:
                    discovered[skill.name] = skill
        self._skills = discovered
        logger.debug("skills.discovered", count=len(discovered))
        return dict(discovered)

    def _parse_skill_file(self, skill_file: Path, root: Path) -> SkillDefinition | None:
        try:
            raw = skill_file.read_text(encoding="utf-8")
        except OSError as exc:
            logger.warning("skills.read_failed", path=str(skill_file), error=str(exc))
            return None
        meta, _ = _split_frontmatter(raw)
        name = str(meta.get("name") or skill_file.parent.name).strip()
        description = str(meta.get("description") or "").strip()
        if not name or not description:
            logger.debug("skills.invalid_frontmatter", path=str(skill_file))
            return None
        extra_meta = meta.get("metadata")
        return SkillDefinition(
            name=name,
            description=description,
            path=skill_file,
            source_root=root,
            allowed_tools=_parse_allowed_tools(meta.get("allowed-tools")),
            compatibility=str(meta.get("compatibility") or "").strip(),
            license=str(meta.get("license") or "").strip(),
            metadata=extra_meta if isinstance(extra_meta, dict) else {},
        )

    def list_skills(self, refresh: bool = False) -> list[SkillDefinition]:
        """Return all indexed skills (scanning on first access or when refresh=True)."""
        if refresh or not self._skills:
            self.discover()
        return list(self._skills.values())

    def get(self, name: str, refresh: bool = False) -> SkillDefinition | None:
        """Look up a skill by exact name."""
        if refresh or not self._skills:
            self.discover()
        return self._skills.get(name)

    def match(self, query: str, limit: int = 5) -> list[SkillDefinition]:
        """Return skills matching query terms in name or description."""
        terms = [t for t in query.lower().split() if t]
        if not terms:
            return self.list_skills()[:limit]
        scored: list[tuple[int, SkillDefinition]] = []
        for skill in self.list_skills():
            haystack = f"{skill.name} {skill.description}".lower()
            hits = sum(1 for t in terms if t in haystack)
            if hits:
                scored.append((hits, skill))
        scored.sort(key=lambda item: (-item[0], item[1].name))
        return [skill for _, skill in scored[:limit]]


skill_registry = SkillRegistry()
