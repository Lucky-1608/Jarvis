"""
Jarvis OS — Central Policy Enforcement & Emergency Governance Engine.

Evaluates EVERY protected tool invocation deterministically using:
- Authenticated actor & role
- Deployment profile (strictly isolating `public_demo` from private device/OS tools)
- Requested tool & canonical validated arguments
- Target resource / device
- Deterministic 4-tier risk classification (low / medium / high / prohibited)
- Prompt-injection / untrusted-content context
- Durable single-use approval state
- Emergency controls (global pause, revoked tools, cancelled plans)
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from typing import Any

import structlog

from jarvis.config.settings import get_settings
from jarvis.security.approvals import approval_service
from jarvis.security.audit import record_audit_event
from jarvis.security.prompt_guard import scan_for_prompt_injection
from jarvis.security.taint import TaintSet, check_taint, detect_args_taint
from jarvis.server.auth import AuthPrincipal
from jarvis.tools.base import RiskLevel, Tool, ToolCategory

logger = structlog.get_logger(__name__)

# Tools unconditionally prohibited in `public_demo` deployment profile
PUBLIC_DEMO_PROHIBITED_TOOLS: frozenset[str] = frozenset(
    {
        "run_command",
        "execute_command",
        "open_app",
        "close_app",
        "press_key",
        "write_file",
        "take_screenshot",
        "analyze_screen",
        "find_element",
        "read_screen_error",
        "desktop_mouse_move",
        "desktop_mouse_click",
        "desktop_mouse_drag",
        "desktop_get_cursor",
        "desktop_keyboard_type",
        "desktop_type_stream",
        "desktop_keyboard_hotkey",
        "desktop_window_manager",
        "desktop_launch_app",
        "desktop_close_app",
        "desktop_scroll",
        "desktop_drag_drop",
        "desktop_screen_capture",
        "desktop_uia_inspect",
        "desktop_uia_click",
        "desktop_read_clipboard",
        "desktop_show_notification",
        "mobile_tap",
        "mobile_type",
        "mobile_scroll",
        "mobile_read_screen",
        "mobile_get_location",
        "mobile_get_battery",
        "mobile_send_sms",
        "mobile_make_call",
        "mobile_show_notification",
        "DockerRunTool",
        "DockerBuildTool",
        "JupyterExecutionTool",
        "NetworkScannerTool",
        "stage_skill_for_review",
    }
)

# Deterministic risk overrides ensuring high-impact tools cannot masquerade as LOW
DETERMINISTIC_RISK_OVERRIDES: dict[str, RiskLevel] = {
    "JupyterExecutionTool": RiskLevel.PROHIBITED,
    "run_command": RiskLevel.HIGH,
    "execute_command": RiskLevel.HIGH,
    "write_file": RiskLevel.HIGH,
    "close_app": RiskLevel.HIGH,
    "DockerRunTool": RiskLevel.HIGH,
    "DockerBuildTool": RiskLevel.HIGH,
    "SQLQueryTool": RiskLevel.HIGH,
    "NetworkScannerTool": RiskLevel.HIGH,
    "GitHubPRTool": RiskLevel.HIGH,
    "GitHubReviewTool": RiskLevel.HIGH,
    "mobile_send_sms": RiskLevel.HIGH,
    "mobile_make_call": RiskLevel.HIGH,
    "gmail_send_message": RiskLevel.HIGH,
    "gmail_reply_to_message": RiskLevel.HIGH,
    "calendar_delete_event": RiskLevel.HIGH,
    "drive_share_file": RiskLevel.HIGH,
    "tasks_delete_task": RiskLevel.HIGH,
    "stage_skill_for_review": RiskLevel.HIGH,
    "claude_code": RiskLevel.HIGH,
    "v_nexus_api_call": RiskLevel.HIGH,
    "PublishMarkdownTool": RiskLevel.HIGH,
    "browser_extract": RiskLevel.MEDIUM,
    "drive_create_folder": RiskLevel.MEDIUM,
    "gmail_draft_message": RiskLevel.MEDIUM,
    "gmail_modify_labels": RiskLevel.MEDIUM,
    "sheets_create": RiskLevel.MEDIUM,
    "tasks_create_task": RiskLevel.MEDIUM,
    "tasks_update_task": RiskLevel.MEDIUM,
    "play_music": RiskLevel.MEDIUM,
    "desktop_show_notification": RiskLevel.MEDIUM,
    "mobile_show_notification": RiskLevel.MEDIUM,
    "GenerateImageTool": RiskLevel.MEDIUM,
    "open_app": RiskLevel.MEDIUM,
    "press_key": RiskLevel.MEDIUM,
    "desktop_mouse_move": RiskLevel.MEDIUM,
    "desktop_mouse_click": RiskLevel.MEDIUM,
    "desktop_mouse_drag": RiskLevel.MEDIUM,
    "desktop_get_cursor": RiskLevel.LOW,
    "desktop_keyboard_type": RiskLevel.MEDIUM,
    "desktop_type_stream": RiskLevel.MEDIUM,
    "desktop_keyboard_hotkey": RiskLevel.MEDIUM,
    "desktop_window_manager": RiskLevel.MEDIUM,
    "desktop_launch_app": RiskLevel.MEDIUM,
    "desktop_close_app": RiskLevel.HIGH,
    "desktop_scroll": RiskLevel.MEDIUM,
    "desktop_drag_drop": RiskLevel.MEDIUM,
    "desktop_screen_capture": RiskLevel.MEDIUM,
    "desktop_uia_inspect": RiskLevel.LOW,
    "desktop_uia_click": RiskLevel.MEDIUM,
    "desktop_read_clipboard": RiskLevel.MEDIUM,
    "browser_navigate": RiskLevel.MEDIUM,
    "browser_click": RiskLevel.MEDIUM,
    "browser_fill": RiskLevel.MEDIUM,
    "mobile_tap": RiskLevel.MEDIUM,
    "mobile_type": RiskLevel.MEDIUM,
    "mobile_scroll": RiskLevel.MEDIUM,
    "take_screenshot": RiskLevel.MEDIUM,
    "analyze_screen": RiskLevel.MEDIUM,
    "sync_obsidian_note": RiskLevel.MEDIUM,
    "whatsapp_send_message": RiskLevel.MEDIUM,
    "telegram_send_message": RiskLevel.MEDIUM,
    "n8n_workflows": RiskLevel.MEDIUM,
    "calendar_create_event": RiskLevel.MEDIUM,
    "calendar_update_event": RiskLevel.MEDIUM,
    "docs_create": RiskLevel.MEDIUM,
    "docs_append": RiskLevel.MEDIUM,
    "sheets_write_range": RiskLevel.MEDIUM,
    "sheets_append_row": RiskLevel.MEDIUM,
    "drive_upload_file": RiskLevel.MEDIUM,
}

_PROHIBITED_COMMAND_PATTERNS = [
    re.compile(r"(?i)\brm\s+-[a-z]*r[a-z]*f\s+/(?:\s|$)"),
    re.compile(
        r"(?i)\b(?:format\s+[a-z]:|mkfs\.|dd\s+if=/dev/|shutdown\s+/s|del\s+/f\s+/s\s+/q\s+c:\\)"
    ),
    re.compile(r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:"),
    re.compile(r"(?i)curl\s+.*\|\s*(?:ba)?sh"),
]


@dataclass(frozen=True)
class PolicyDecision:
    decision: str  # allow | require_approval | deny
    risk_level: RiskLevel
    reason: str
    approval_id: str | None = None


class PolicyEngine:
    """Central deterministic policy enforcement and emergency governance service."""

    def __init__(self) -> None:
        self._global_autonomous_paused: bool = False
        self._revoked_tools: set[str] = set()
        self._cancelled_plans: set[str] = set()
        self._emergency_hooks: list[Any] = []
        self._state_persisted = True
        self._load_emergency_state()

    def _state_file(self):
        from pathlib import Path

        from jarvis.config.settings import PROJECT_ROOT

        return Path(PROJECT_ROOT) / "data" / "emergency_state.json"

    def _load_emergency_state(self) -> None:
        try:
            path = self._state_file()
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                revoked = data.get("revoked_tools", [])
                if (
                    type(data.get("global_autonomous_paused")) is not bool
                    or not isinstance(revoked, list)
                    or not all(isinstance(t, str) for t in revoked)
                ):
                    raise ValueError("Invalid emergency state")
                self._global_autonomous_paused = data["global_autonomous_paused"]
                self._revoked_tools = set(revoked)
        except (OSError, ValueError, AttributeError) as exc:
            self._state_persisted = False
            self._global_autonomous_paused = True
            logger.error("policy.emergency_state_unreadable", error_type=type(exc).__name__)

    def _persist_emergency_state(self) -> None:
        tmp: str | None = None
        try:
            path = self._state_file()
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                delete=False,
                dir=path.parent,
                prefix="emergency-",
            ) as stream:
                tmp = stream.name
                json.dump(
                    {
                        "global_autonomous_paused": self._global_autonomous_paused,
                        "revoked_tools": sorted(self._revoked_tools),
                    },
                    stream,
                )
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, path)
            self._state_persisted = True
        except OSError as exc:
            self._state_persisted = False
            self._global_autonomous_paused = True
            logger.error("policy.emergency_state_write_failed", error_type=type(exc).__name__)
            if tmp:
                from contextlib import suppress
                from pathlib import Path

                with suppress(OSError):
                    Path(tmp).unlink(missing_ok=True)

    def register_emergency_stop_hook(self, callback: Any) -> None:
        """Register a synchronous hook called immediately when global emergency stop triggers."""
        if callback not in self._emergency_hooks:
            self._emergency_hooks.append(callback)

    # -- Emergency Controls -------------------------------------------------

    def pause_autonomous_execution(self) -> None:
        self._global_autonomous_paused = True
        self._persist_emergency_state()
        for hook in list(self._emergency_hooks):
            try:
                hook()
            except Exception as exc:
                logger.warning("policy.emergency_hook_failed", error=str(exc))

    def resume_autonomous_execution(self) -> None:
        self._global_autonomous_paused = False
        self._persist_emergency_state()

    @property
    def is_paused(self) -> bool:
        return self._global_autonomous_paused

    def revoke_tool(self, tool_name: str) -> None:
        self._revoked_tools.add(tool_name)
        self._persist_emergency_state()

    def restore_tool(self, tool_name: str) -> None:
        self._revoked_tools.discard(tool_name)
        self._persist_emergency_state()

    def cancel_plan(self, plan_id: str) -> None:
        self._cancelled_plans.add(plan_id)

    def is_plan_cancelled(self, plan_id: str | None) -> bool:
        return bool(plan_id and plan_id in self._cancelled_plans)

    def emergency_status(self) -> dict[str, Any]:
        return {
            "global_autonomous_paused": self._global_autonomous_paused,
            "revoked_tools": sorted(self._revoked_tools),
            "cancelled_plans_count": len(self._cancelled_plans),
            "state_persisted": self._state_persisted,
            "deployment_profile": get_settings().server.deployment_profile,
        }

    # -- Risk Classification ------------------------------------------------

    def classify_risk(self, tool: Tool, validated_args: dict[str, Any]) -> RiskLevel:
        name = tool.name
        profile = get_settings().server.deployment_profile

        if profile == "public_demo" and (
            name in PUBLIC_DEMO_PROHIBITED_TOOLS or tool.metadata.category == ToolCategory.DESKTOP
        ):
            return RiskLevel.PROHIBITED

        if name == "v_nexus_api_call":
            http_method = str(validated_args.get("method", "GET")).upper()
            level = RiskLevel.LOW if http_method == "GET" else RiskLevel.HIGH
        elif name in DETERMINISTIC_RISK_OVERRIDES:
            level = DETERMINISTIC_RISK_OVERRIDES[name]
        else:
            level = tool.risk_level
        if level == RiskLevel.LOW and tool.metadata.side_effects in {
            "write_local",
            "write_external",
            "device_control",
            "code_exec",
        }:
            level = RiskLevel.MEDIUM

        # Inspect command/code arguments for destructive patterns
        for key in ("command", "cmd", "code", "query", "sql"):
            val = validated_args.get(key)
            if isinstance(val, str):
                for pat in _PROHIBITED_COMMAND_PATTERNS:
                    if pat.search(val):
                        return RiskLevel.PROHIBITED

        # Docker flag injection check
        if name == "DockerRunTool":
            raw_img = str(validated_args.get("image", ""))
            raw_cmd = str(validated_args.get("command", ""))
            if raw_img.startswith("-") or any(
                flag in raw_cmd for flag in ("--privileged", "--net=host", "--pid=host", "-v /:")
            ):
                return RiskLevel.PROHIBITED

        return level

    # -- Enforcement Gateway ------------------------------------------------

    async def evaluate_tool_call(
        self,
        *,
        principal: AuthPrincipal | None,
        tool: Tool,
        validated_args: dict[str, Any],
        approval_id: str | None = None,
        target_resource: str = "",
        plan_id: str | None = None,
        step_id: str | None = None,
        untrusted_context: bool = False,
        correlation_id: str | None = None,
        create_approval_if_needed: bool = True,
        taint: TaintSet | None = None,
    ) -> PolicyDecision:
        """Deterministically allow, pause for durable approval, or deny a tool call."""
        actor_id = principal.user_id if principal else None
        org_id = principal.organization_id if principal else None
        actor_role = principal.role if principal else "viewer"
        if principal is None or actor_id is None:
            return PolicyDecision("deny", RiskLevel.PROHIBITED, "Authenticated actor required")
        if tool.name in {"play_music", "claude_code"}:
            return PolicyDecision(
                "deny", RiskLevel.PROHIBITED, "External action is not implemented"
            )
        # 1. Global emergency pause & plan cancellation
        if self._global_autonomous_paused:
            return PolicyDecision(
                decision="deny",
                risk_level=RiskLevel.HIGH,
                reason="Autonomous execution is globally paused by emergency control",
            )
        if self.is_plan_cancelled(plan_id):
            return PolicyDecision(
                decision="deny",
                risk_level=RiskLevel.LOW,
                reason=f"Execution plan '{plan_id}' has been cancelled",
            )

        # 2. Explicitly revoked tool
        if tool.name in self._revoked_tools:
            await record_audit_event(
                "policy.tool_revoked_denied",
                user_id=actor_id,
                organization_id=org_id,
                actor_role=actor_role,
                resource_type="tool",
                resource_id=tool.name,
                correlation_id=correlation_id,
                outcome="denied",
            )
            return PolicyDecision(
                decision="deny",
                risk_level=RiskLevel.PROHIBITED,
                reason=f"Tool '{tool.name}' has been revoked by emergency governance",
            )

        # 3. Deterministic risk classification
        risk = self.classify_risk(tool, validated_args)
        if risk == RiskLevel.PROHIBITED:
            await record_audit_event(
                "policy.prohibited_blocked",
                user_id=actor_id,
                organization_id=org_id,
                actor_role=actor_role,
                resource_type="tool",
                resource_id=tool.name,
                correlation_id=correlation_id,
                outcome="denied",
                details={"reason": "Prohibited by policy or deployment profile"},
            )
            return PolicyDecision(
                decision="deny",
                risk_level=RiskLevel.PROHIBITED,
                reason=f"Tool '{tool.name}' is prohibited under current policy/profile",
            )

        scopes = set(principal.scopes) if principal else set()
        if tool.plugin_id:
            from jarvis.plugins.sdk import plugin_sdk

            permitted, reason = plugin_sdk.check_tool_allowed(tool.plugin_id, scopes)
            if not permitted:
                return PolicyDecision("deny", RiskLevel.HIGH, reason)
        if (
            tool.name.startswith("graph_") or tool.name == "GraphQueryTool"
        ) and principal.device_id:
            return PolicyDecision("deny", RiskLevel.HIGH, "Graphs require an owner session")
        required = set(tool.metadata.required_permissions)
        if ("*" not in scopes and required - scopes) or (
            principal
            and principal.device_id
            and "*" not in scopes
            and f"tool:{tool.name}" not in scopes
            and "tools:execute" not in scopes
        ):
            return PolicyDecision("deny", RiskLevel.HIGH, "Credential is missing tool permissions")

        if principal.device_id and (
            tool.metadata.category == ToolCategory.DESKTOP or tool.name.startswith("desktop_")
        ):
            return PolicyDecision("deny", RiskLevel.HIGH, "Desktop requires a user session")

        account_scoped = tool.name.startswith(("docs_", "drive_"))
        owner_tool = (
            tool.name.startswith(("browser_", "mobile_"))
            or tool.name
            in {
                "whatsapp_send_message",
                "telegram_send_message",
                "v_nexus_api_call",
                "VectorSearchTool",
                "GraphQueryTool",
            }
            or tool.metadata.source in {"mcp", "rest", "learned"}
            or tool.metadata.source.startswith("mcp:")
            or tool.metadata.category
            in {
                ToolCategory.FILE,
                ToolCategory.DESKTOP,
                ToolCategory.CODE,
                ToolCategory.SYSTEM,
                ToolCategory.BROWSER,
                ToolCategory.MEMORY,
                ToolCategory.DEVOPS,
            }
        )
        if (
            owner_tool
            and not account_scoped
            and not (principal and principal.user_id == 1 and principal.is_admin)
        ):
            return PolicyDecision("deny", RiskLevel.HIGH, "Tool accesses owner-scoped resources")

        if actor_role in ("viewer", "demo") and "*" not in scopes and risk != RiskLevel.LOW:
            return PolicyDecision(
                "deny", risk, "This credential cannot authorize protected operations"
            )

        # 3b. Information-flow taint sink policy (block PII/SECRET exfiltration)
        effective_taint = (taint or TaintSet()).union(detect_args_taint(validated_args))
        taint_violation = check_taint(tool.name, effective_taint)
        if taint_violation is not None:
            await record_audit_event(
                "policy.taint_violation_denied",
                user_id=actor_id,
                organization_id=org_id,
                actor_role=actor_role,
                resource_type="tool",
                resource_id=tool.name,
                correlation_id=correlation_id,
                outcome="denied",
                details={"reason": taint_violation, "taint": effective_taint.to_list()},
            )
            return PolicyDecision(
                decision="deny",
                risk_level=RiskLevel.PROHIBITED,
                reason=taint_violation,
            )

        # 4. Prompt-injection escalation guard on untrusted contexts or suspicious args
        if untrusted_context and risk != RiskLevel.LOW and not approval_id:
            return await self._require_approval(
                actor_id=actor_id,
                org_id=org_id,
                tool=tool,
                validated_args=validated_args,
                risk=RiskLevel.HIGH,
                reason=(
                    "Untrusted external content cannot escalate to non-read-only tools "
                    "without human approval"
                ),
                target_resource=target_resource,
                plan_id=plan_id,
                step_id=step_id,
                correlation_id=correlation_id,
                create_approval=create_approval_if_needed,
            )

        for v in validated_args.values():
            if isinstance(v, str):
                scan = scan_for_prompt_injection(v)
                if (
                    scan.suspicious
                    and scan.severity == "high"
                    and risk != RiskLevel.LOW
                    and not approval_id
                ):
                    return PolicyDecision(
                        decision="deny",
                        risk_level=RiskLevel.PROHIBITED,
                        reason=(
                            "Blocked suspected prompt-injection payload "
                            f"({', '.join(scan.matched_rules)})"
                        ),
                    )

        # 6. Auto-allow authorized LOW-risk operations
        if risk == RiskLevel.LOW:
            return PolicyDecision(
                decision="allow",
                risk_level=RiskLevel.LOW,
                reason="Authorized low-risk operation",
            )

        # 7. MEDIUM / HIGH risk requires valid durable single-use approval
        if approval_id:
            ok, msg = await approval_service.consume_atomically(
                approval_id,
                actor_user_id=actor_id,
                actor_role=actor_role,
                tool_name=tool.name,
                validated_args=validated_args,
                target_resource=target_resource,
                correlation_id=correlation_id,
                plan_id=plan_id,
                step_id=step_id,
                organization_id=org_id,
            )
            if ok:
                return PolicyDecision(
                    decision="allow",
                    risk_level=risk,
                    reason=msg,
                    approval_id=approval_id,
                )
            return PolicyDecision(
                decision="deny",
                risk_level=risk,
                reason=f"Approval verification failed: {msg}",
                approval_id=approval_id,
            )

        return await self._require_approval(
            actor_id=actor_id,
            org_id=org_id,
            tool=tool,
            validated_args=validated_args,
            risk=risk,
            reason=(
                f"Tool '{tool.name}' is classified as {risk.value}-risk and requires "
                "explicit human approval"
            ),
            target_resource=target_resource,
            plan_id=plan_id,
            step_id=step_id,
            correlation_id=correlation_id,
            create_approval=create_approval_if_needed,
        )

    async def _require_approval(
        self,
        *,
        actor_id: int | None,
        org_id: int | None,
        tool: Tool,
        validated_args: dict[str, Any],
        risk: RiskLevel,
        reason: str,
        target_resource: str,
        plan_id: str | None,
        step_id: str | None,
        correlation_id: str | None,
        create_approval: bool,
    ) -> PolicyDecision:
        created_id: str | None = None
        if create_approval:
            rec = await approval_service.create_request(
                user_id=actor_id,
                organization_id=org_id,
                tool_name=tool.name,
                validated_args=validated_args,
                risk_level=risk.value,
                reason=reason,
                target_resource=target_resource,
                plan_id=plan_id,
                step_id=step_id,
                correlation_id=correlation_id,
            )
            created_id = str(rec.id)
        return PolicyDecision(
            decision="require_approval",
            risk_level=risk,
            reason=reason,
            approval_id=created_id,
        )


policy_engine = PolicyEngine()
