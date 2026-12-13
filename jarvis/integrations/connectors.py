"""
Jarvis OS — External Connector Catalog & Honest Connection Status.

Every connector declares the environment variables that authorize it, its auth
style and the read-only probe used to verify it. Status reports are derived from
the live process environment only; placeholder values from ``.env.example`` are
never treated as credentials, and no connector is ever reported as connected
without a successful probe.

Connectors that cannot be verified without SDKs or an interactive OAuth grant
return ``status="unverified"`` with the exact reason. That is deliberate: a
credential file existing is not proof of a working connection.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any

import structlog

from jarvis.security.audit import redact_sensitive_data

logger = structlog.get_logger(__name__)

_PLACEHOLDER_MARKERS = (
    "your_",
    "your-",
    "secret_your",
    "changeme",
    "replace_me",
    "<",
    "xxxx",
)


@dataclass(frozen=True)
class ConnectorSpec:
    connector_id: str
    name: str
    category: str
    auth_kind: str  # token | oauth | basic | socket | signing | none
    required_env: tuple[str, ...] = ()
    optional_env: tuple[str, ...] = ()
    default_base_url: str = ""
    probe_kind: str = "http"  # http | socket | oauth_grant | signing | env_only
    probe_method: str = "GET"
    probe_path: str = ""
    probe_base_env: str = ""
    headers_env: str = ""
    docs: str = ""
    # Any-of group: connector is configured when at least one of these is set.
    required_any_env: tuple[str, ...] = ()


def _is_placeholder(value: str) -> bool:
    lowered = value.strip().lower()
    if not lowered:
        return True
    return any(marker in lowered for marker in _PLACEHOLDER_MARKERS)


def _env_value(name: str) -> str:
    raw = str(os.getenv(name, "") or "").strip()
    return "" if _is_placeholder(raw) else raw


SPECS: tuple[ConnectorSpec, ...] = (
    ConnectorSpec(
        "github",
        "GitHub",
        "code",
        "token",
        ("GITHUB_TOKEN",),
        ("GITHUB_API_URL",),
        "https://api.github.com",
        probe_path="/user",
        probe_base_env="GITHUB_API_URL",
        docs="Read-only user probe; repository access still depends on token scopes.",
    ),
    ConnectorSpec(
        "gitlab",
        "GitLab",
        "code",
        "token",
        ("GITLAB_TOKEN",),
        ("GITLAB_URL",),
        "https://gitlab.com/api/v4",
        probe_path="/user",
        probe_base_env="GITLAB_URL",
        docs="Uses PRIVATE-TOKEN auth; self-hosted GitLab via GITLAB_URL.",
    ),
    ConnectorSpec(
        "notion",
        "Notion",
        "docs",
        "token",
        ("NOTION_API_KEY",),
        default_base_url="https://api.notion.com/v1",
        probe_path="/users/me",
        docs="Notion-Version header is pinned by the adapter contract.",
    ),
    ConnectorSpec(
        "figma",
        "Figma",
        "design",
        "token",
        ("FIGMA_TOKEN",),
        default_base_url="https://api.figma.com/v1",
        probe_path="/me",
        docs="Uses X-Figma-Token auth.",
    ),
    ConnectorSpec(
        "google_workspace",
        "Google Workspace (Gmail/Calendar/Drive)",
        "workspace",
        "oauth",
        ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"),
        probe_kind="oauth_grant",
        docs="Requires a per-user OAuth grant; client id alone is not a connection.",
    ),
    ConnectorSpec(
        "outlook",
        "Outlook / Microsoft 365",
        "workspace",
        "oauth",
        ("MICROSOFT_CLIENT_ID", "MICROSOFT_CLIENT_SECRET"),
        probe_kind="oauth_grant",
        docs="Requires a delegated Microsoft Graph token.",
    ),
    ConnectorSpec(
        "slack",
        "Slack",
        "messaging",
        "token",
        ("SLACK_BOT_TOKEN",),
        default_base_url="https://slack.com/api",
        probe_method="POST",
        probe_path="/auth.test",
        docs="auth.test validates the bot token without posting messages.",
    ),
    ConnectorSpec(
        "discord",
        "Discord",
        "messaging",
        "token",
        ("DISCORD_BOT_TOKEN",),
        default_base_url="https://discord.com/api/v10",
        probe_path="/users/@me",
        docs="Bot-token user probe; requires the bot to be in a guild for channel work.",
    ),
    ConnectorSpec(
        "telegram",
        "Telegram",
        "messaging",
        "token",
        ("TELEGRAM_BOT_TOKEN",),
        default_base_url="https://api.telegram.org",
        probe_kind="template",
        probe_path="/bot{token}/getMe",
        docs="Token is embedded in the URL; errors are redacted before returning.",
    ),
    ConnectorSpec(
        "whatsapp",
        "WhatsApp Bridge",
        "messaging",
        "none",
        ("WHATSAPP_OWNER_NUMBER",),
        ("WHATSAPP_BRIDGE_URL", "WHATSAPP_BRIDGE_PORT"),
        default_base_url="http://127.0.0.1:3002",
        probe_kind="socket",
        docs="Local bridge only; live verification requires a paired device session.",
    ),
    ConnectorSpec(
        "homeassistant",
        "Home Assistant",
        "iot",
        "token",
        ("HOMEASSISTANT_URL", "HOMEASSISTANT_TOKEN"),
        probe_path="/api/",
        probe_base_env="HOMEASSISTANT_URL",
        docs="Read-only API root probe.",
    ),
    ConnectorSpec(
        "docker",
        "Docker Engine",
        "infra",
        "socket",
        ("DOCKER_HOST",),
        probe_kind="socket",
        docs="Needs a daemon socket; Windows named pipes are not probed.",
    ),
    ConnectorSpec(
        "ssh",
        "SSH",
        "infra",
        "basic",
        ("JARVIS_SSH_HOST",),
        ("JARVIS_SSH_USER", "JARVIS_SSH_KEY_PATH", "JARVIS_SSH_PORT"),
        probe_kind="socket",
        docs="Key-based only; host key verification required by the adapter.",
    ),
    ConnectorSpec(
        "rest",
        "REST API",
        "custom",
        "token",
        ("JARVIS_REST_BASE_URL",),
        ("JARVIS_REST_TOKEN",),
        probe_base_env="JARVIS_REST_BASE_URL",
        docs="Generic JSON client; token optional for same-host services.",
    ),
    ConnectorSpec(
        "webhooks",
        "Outbound Webhooks",
        "custom",
        "none",
        ("JARVIS_WEBHOOK_URL",),
        ("JARVIS_WEBHOOK_SECRET",),
        probe_method="HEAD",
        probe_base_env="JARVIS_WEBHOOK_URL",
        docs="HEAD probe only; delivery semantics belong to the receiving service.",
    ),
    ConnectorSpec(
        "s3",
        "S3-Compatible Storage",
        "storage",
        "signing",
        ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"),
        ("S3_ENDPOINT_URL", "AWS_REGION"),
        probe_kind="signing",
        docs="Operations require SigV4 signing; status is credential presence only.",
    ),
    ConnectorSpec(
        "aws",
        "AWS",
        "cloud",
        "signing",
        ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"),
        ("AWS_REGION",),
        probe_kind="signing",
        docs="SigV4 request signing not implemented in this adapter.",
    ),
    ConnectorSpec(
        "azure",
        "Azure",
        "cloud",
        "oauth",
        ("AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "AZURE_TENANT_ID"),
        probe_kind="oauth_grant",
        docs="Client-credential token exchange not implemented here.",
    ),
    ConnectorSpec(
        "gcp",
        "Google Cloud",
        "cloud",
        "signing",
        ("GOOGLE_APPLICATION_CREDENTIALS",),
        probe_kind="signing",
        docs="Service-account JWT exchange not implemented here.",
    ),
    ConnectorSpec(
        "cloudflare",
        "Cloudflare",
        "cloud",
        "token",
        ("CLOUDFLARE_API_TOKEN",),
        default_base_url="https://api.cloudflare.com/client/v4",
        probe_path="/user/tokens/verify",
        docs="Token verification endpoint; does not imply zone access.",
    ),
    ConnectorSpec(
        "v_nexus",
        "V-Nexus / LifeOS",
        "knowledge",
        "token",
        (),
        ("VNEXUS_BASE_URL",),
        probe_kind="env_only",
        required_any_env=("VNEXUS_PAT", "LIFEOS_PAT"),
        docs=(
            "Tasks, notes, goals, habits, finances, teams and ideas via the "
            "V-Nexus API. Set VNEXUS_BASE_URL to enable live probing."
        ),
    ),
)

_SPEC_BY_ID = {spec.connector_id: spec for spec in SPECS}


@dataclass
class ConnectorStatus:
    connector_id: str
    name: str
    category: str
    auth_kind: str
    configured: bool
    status: str
    required_env: list[str] = field(default_factory=list)
    missing_env: list[str] = field(default_factory=list)
    optional_env: list[str] = field(default_factory=list)
    docs: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.connector_id,
            "name": self.name,
            "category": self.category,
            "auth_kind": self.auth_kind,
            "configured": self.configured,
            "status": self.status,
            "required_env": self.required_env,
            "missing_env": self.missing_env,
            "optional_env": self.optional_env,
            "docs": self.docs,
        }


class ConnectorNotConfiguredError(RuntimeError):
    """Raised when a connector is used without its required credentials."""


ConnectorNotConfigured = ConnectorNotConfiguredError


class ConnectorRegistry:
    """Catalog + honest readiness probes for every supported integration."""

    def __init__(self, specs: tuple[ConnectorSpec, ...] = SPECS) -> None:
        self._specs = {spec.connector_id: spec for spec in specs}

    def get(self, connector_id: str) -> ConnectorSpec:
        spec = self._specs.get(connector_id)
        if spec is None:
            raise KeyError(f"Unknown connector '{connector_id}'")
        return spec

    def list_specs(self) -> list[ConnectorSpec]:
        return list(self._specs.values())

    def status(self, connector_id: str) -> ConnectorStatus:
        spec = self.get(connector_id)
        missing = [name for name in spec.required_env if not _env_value(name)]
        if spec.required_any_env and not any(_env_value(n) for n in spec.required_any_env):
            missing.append("|".join(spec.required_any_env))
        configured = not missing
        if configured and spec.probe_kind in ("oauth_grant", "signing"):
            state = "configured_unverified"
        elif configured and spec.probe_kind in ("socket", "env_only"):
            state = "configured_unverified"
        else:
            state = "configured" if configured else "unconfigured"
        return ConnectorStatus(
            connector_id=spec.connector_id,
            name=spec.name,
            category=spec.category,
            auth_kind=spec.auth_kind,
            configured=configured,
            status=state,
            required_env=list(spec.required_env),
            missing_env=missing,
            optional_env=list(spec.optional_env),
            docs=spec.docs,
        )

    def list_statuses(self) -> list[dict[str, Any]]:
        return [self.status(spec.connector_id).to_dict() for spec in self._specs.values()]

    def _resolve_base(self, spec: ConnectorSpec) -> str:
        if spec.probe_base_env:
            base = _env_value(spec.probe_base_env)
            if base:
                return base.rstrip("/")
        return spec.default_base_url.rstrip("/")

    @staticmethod
    def _auth_headers(spec: ConnectorSpec) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if spec.connector_id == "github":
            headers["Authorization"] = f"Bearer {_env_value('GITHUB_TOKEN')}"
        elif spec.connector_id == "gitlab":
            headers["PRIVATE-TOKEN"] = _env_value("GITLAB_TOKEN")
        elif spec.connector_id == "notion":
            headers["Authorization"] = f"Bearer {_env_value('NOTION_API_KEY')}"
            headers["Notion-Version"] = "2022-06-28"
        elif spec.connector_id == "figma":
            headers["X-Figma-Token"] = _env_value("FIGMA_TOKEN")
        elif spec.connector_id in ("slack", "discord", "cloudflare"):
            headers["Authorization"] = f"Bearer {_env_value(spec.required_env[0])}"
        elif spec.connector_id == "homeassistant":
            headers["Authorization"] = f"Bearer {_env_value('HOMEASSISTANT_TOKEN')}"
        elif spec.connector_id == "rest":
            token = _env_value("JARVIS_REST_TOKEN")
            if token:
                headers["Authorization"] = f"Bearer {token}"
        elif spec.connector_id == "webhooks":
            token = _env_value("JARVIS_WEBHOOK_SECRET")
            if token:
                headers["X-Webhook-Secret"] = token
        return headers

    async def probe(self, connector_id: str, *, transport: Any = None) -> dict[str, Any]:
        """Probe a configured connector. Never fabricates a successful connection."""
        spec = self.get(connector_id)
        status = self.status(connector_id)
        if not status.configured:
            return {
                "connector": connector_id,
                "status": "blocked",
                "reason": "missing credentials",
                "missing_env": status.missing_env,
                "checked_at": time.time(),
            }
        if spec.probe_kind == "oauth_grant":
            return {
                "connector": connector_id,
                "status": "blocked",
                "reason": "requires an interactive OAuth grant; no delegated token available",
                "checked_at": time.time(),
            }
        if spec.probe_kind == "signing":
            return {
                "connector": connector_id,
                "status": "unverified",
                "reason": (
                    "request signing is not implemented; credentials are present but unproven"
                ),
                "checked_at": time.time(),
            }
        if spec.probe_kind == "socket":
            return {
                "connector": connector_id,
                "status": "unverified",
                "reason": "local socket/daemon probe is not attempted from the API process",
                "checked_at": time.time(),
            }
        if spec.probe_kind == "env_only":
            base = _env_value(spec.optional_env[0]) if spec.optional_env else ""
            return {
                "connector": connector_id,
                "status": "unverified",
                "reason": (
                    f"credentials present; set {spec.optional_env[0]} for a live probe"
                    if spec.optional_env and not base
                    else "credentials present but no approved probe endpoint is configured"
                ),
                "checked_at": time.time(),
            }

        import httpx

        base = self._resolve_base(spec)
        path = spec.probe_path
        if spec.probe_kind == "template":
            path = path.format(token=_env_value("TELEGRAM_BOT_TOKEN"))
        url = f"{base}{path}"
        headers = self._auth_headers(spec)
        started = time.perf_counter()
        try:
            if transport is not None:
                async with httpx.AsyncClient(transport=transport, timeout=10.0) as client:
                    resp = await client.request(spec.probe_method, url, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
                    resp = await client.request(spec.probe_method, url, headers=headers)
        except Exception as exc:
            return {
                "connector": connector_id,
                "status": "error",
                "reason": redact_sensitive_data(str(exc)),
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "checked_at": time.time(),
            }
        latency = round((time.perf_counter() - started) * 1000, 2)
        ok = 200 <= resp.status_code < 300
        body_preview = ""
        try:
            body_preview = resp.text[:300]
        except Exception:
            body_preview = ""
        return {
            "connector": connector_id,
            "status": "ok" if ok else "error",
            "http_status": resp.status_code,
            "latency_ms": latency,
            "reason": "" if ok else redact_sensitive_data(body_preview),
            "checked_at": time.time(),
        }

    async def request_json(
        self,
        connector_id: str,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        transport: Any = None,
    ) -> dict[str, Any]:
        """Authenticated JSON request used by connector tools and adapter tests."""
        spec = self.get(connector_id)
        status = self.status(connector_id)
        if not status.configured:
            raise ConnectorNotConfigured(
                f"Connector '{connector_id}' is missing: {', '.join(status.missing_env)}"
            )
        if spec.probe_kind in ("oauth_grant", "signing", "socket", "env_only"):
            raise ConnectorNotConfigured(
                f"Connector '{connector_id}' has no transport adapter: {spec.docs}"
            )
        import httpx

        base = self._resolve_base(spec)
        url = f"{base}{path if path.startswith('/') else '/' + path}"
        async with httpx.AsyncClient(timeout=15.0, transport=transport, trust_env=False) as client:
            resp = await client.request(
                method.upper(),
                url,
                headers=self._auth_headers(spec),
                json=json_body,
            )
            resp.raise_for_status()
            try:
                return resp.json()
            except ValueError:
                return {"text": resp.text[:2000]}


connector_registry = ConnectorRegistry()
