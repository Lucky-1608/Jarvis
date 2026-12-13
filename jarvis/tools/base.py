"""
Jarvis OS — Universal Tool Base Contract.

Every tool declares:
- Tool identifier, description, category, version
- JSON input schema (parameters) and optional output schema
- Required permissions, deterministic risk level (low/medium/high/prohibited)
- Timeout, retry policy, side effects, idempotency support, verification strategy
- Runtime input validation (`validate_params`)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, StrEnum
from typing import Any


class ToolCategory(StrEnum):
    """Categories for organising tools."""

    __str__ = Enum.__str__

    SYSTEM = "system"
    FILE = "file"
    WEB = "web"
    CODE = "code"
    BROWSER = "browser"
    DESKTOP = "desktop"
    COMMUNICATION = "communication"
    MEMORY = "memory"
    DEVOPS = "devops"
    RESEARCH = "research"
    ANALYTICS = "analytics"
    BUSINESS = "business"
    SUPPORT = "support"
    MCP = "mcp"
    CUSTOM = "custom"


class RiskLevel(StrEnum):
    """Deterministic risk classification enforced by the Policy Engine."""

    __str__ = Enum.__str__

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    PROHIBITED = "prohibited"


@dataclass
class ToolParameter:
    """Schema for a single tool parameter."""

    name: str
    type: str  # "string" | "integer" | "number" | "boolean" | "array" | "object"
    description: str
    required: bool = True
    default: Any = None
    enum: list[str] | None = None


@dataclass
class ToolMetadata:
    """Full contract metadata for a registered tool."""

    name: str
    description: str
    category: ToolCategory = ToolCategory.CUSTOM
    parameters: list[ToolParameter] = field(default_factory=list)
    dangerous: bool = False  # backward-compatible alias; synced with risk_level
    version: str = "1.0.0"
    risk_level: RiskLevel | None = None
    output_schema: dict[str, Any] = field(default_factory=dict)
    required_permissions: list[str] = field(default_factory=list)
    timeout_s: float = 30.0
    max_retries: int = 1
    side_effects: str = (
        "none"  # none | read_external | write_local | write_external | device_control | code_exec
    )
    idempotent: bool = True
    verification_strategy: str = "result_check"
    source: str = "builtin"  # builtin | plugin | mcp | rest | learned

    def __post_init__(self) -> None:
        if self.risk_level is None:
            self.risk_level = RiskLevel.HIGH if self.dangerous else RiskLevel.LOW
        elif self.risk_level in (RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.PROHIBITED):
            self.dangerous = True

    def validate_params(self, raw_params: dict[str, Any] | None) -> dict[str, Any]:
        """Validate and normalize arguments against declared ToolParameters."""
        params = dict(raw_params or {})
        validated: dict[str, Any] = {}
        param_map = {p.name: p for p in self.parameters}

        for param in self.parameters:
            if param.name not in params or params[param.name] is None:
                if param.default is not None:
                    validated[param.name] = param.default
                    continue
                if param.required:
                    raise ValueError(
                        f"Missing required parameter '{param.name}' for tool '{self.name}'"
                    )
                continue

            val = params[param.name]
            expected = param.type.lower()
            if expected == "string":
                if not isinstance(val, str):
                    val = str(val)
            elif expected == "integer":
                if isinstance(val, bool) or not isinstance(val, int):
                    try:
                        val = int(val)
                    except (TypeError, ValueError) as exc:
                        raise ValueError(
                            f"Parameter '{param.name}' must be an integer for tool '{self.name}'"
                        ) from exc
            elif expected == "number":
                if isinstance(val, bool) or not isinstance(val, (int, float)):
                    try:
                        val = float(val)
                    except (TypeError, ValueError) as exc:
                        raise ValueError(
                            f"Parameter '{param.name}' must be a number for tool '{self.name}'"
                        ) from exc
            elif expected == "boolean":
                if not isinstance(val, bool):
                    if isinstance(val, str) and val.lower() in ("true", "false"):
                        val = val.lower() == "true"
                    else:
                        raise ValueError(
                            f"Parameter '{param.name}' must be a boolean for tool '{self.name}'"
                        )
            elif expected == "array":
                if not isinstance(val, list):
                    raise ValueError(
                        f"Parameter '{param.name}' must be a list for tool '{self.name}'"
                    )
            elif expected == "object":
                if not isinstance(val, dict):
                    raise ValueError(
                        f"Parameter '{param.name}' must be an object for tool '{self.name}'"
                    )

            if param.enum and val not in param.enum:
                raise ValueError(
                    f"Parameter '{param.name}' value {val!r} not in allowed enum {param.enum}"
                )
            validated[param.name] = val

        # Preserve extra params only if the tool declares no explicit parameters
        if not param_map:
            validated.update(params)

        return validated

    def to_openai_schema(self) -> dict[str, Any]:
        properties: dict[str, Any] = {}
        required: list[str] = []

        for param in self.parameters:
            prop: dict[str, Any] = {
                "type": param.type,
                "description": param.description,
            }
            if param.enum:
                prop["enum"] = param.enum
            if param.default is not None:
                prop["default"] = param.default
            properties[param.name] = prop
            if param.required:
                required.append(param.name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }

    def to_descriptor(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "category": self.category.value,
            "version": self.version,
            "dangerous": self.dangerous,
            "risk_level": (self.risk_level or RiskLevel.LOW).value,
            "required_permissions": list(self.required_permissions),
            "timeout_s": self.timeout_s,
            "max_retries": self.max_retries,
            "side_effects": self.side_effects,
            "idempotent": self.idempotent,
            "verification_strategy": self.verification_strategy,
            "source": self.source,
            "output_schema": self.output_schema,
            "parameters": [
                {
                    "name": p.name,
                    "type": p.type,
                    "description": p.description,
                    "required": p.required,
                    "default": p.default,
                    "enum": p.enum,
                }
                for p in self.parameters
            ],
        }


@dataclass
class ToolResult:
    """Standardised result from tool execution."""

    success: bool
    output: Any = None
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    untrusted_data: bool = True

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"success": self.success, "untrusted_data": self.untrusted_data}
        if self.output is not None:
            d["output"] = self.output
        if self.error:
            d["error"] = self.error
        if self.metadata:
            d["metadata"] = self.metadata
        return d


class Tool(ABC):
    """Abstract base class for all Jarvis tools."""

    plugin_id: str | None = None

    @property
    @abstractmethod
    def metadata(self) -> ToolMetadata: ...

    @abstractmethod
    async def execute(self, **params: Any) -> ToolResult: ...

    async def verify(self, result: ToolResult) -> bool:
        return result.success

    async def health_check(self) -> dict[str, Any]:
        return {"tool": self.name, "healthy": True, "source": self.metadata.source}

    @property
    def name(self) -> str:
        return self.metadata.name

    @property
    def is_dangerous(self) -> bool:
        return self.metadata.dangerous

    @property
    def risk_level(self) -> RiskLevel:
        return self.metadata.risk_level or (
            RiskLevel.HIGH if self.metadata.dangerous else RiskLevel.LOW
        )
