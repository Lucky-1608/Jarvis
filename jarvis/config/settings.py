"""
Jarvis OS — Centralized Settings.

All configuration is loaded from environment variables (via .env) with
Pydantic Settings.  Import the singleton ``get_settings()`` wherever
you need configuration values.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# ---------------------------------------------------------------------------
# Root path of the Jarvis project
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ---------------------------------------------------------------------------
# Provider-specific settings
# ---------------------------------------------------------------------------
class OpenCodeSettings(BaseSettings):
    """OpenCode AI provider configuration (primary brain)."""

    model_config = SettingsConfigDict(env_prefix="OPENCODE_", env_file=".env", extra="ignore")

    api_key: str = ""
    api_keys: str = ""
    base_url: str = "https://opencode.ai/zen/v1"
    model: str = ""
    timeout: int = 120
    max_retries: int = 3


class OllamaCloudSettings(BaseSettings):
    """Ollama Cloud AI provider configuration."""

    model_config = SettingsConfigDict(env_prefix="OLLAMA_CLOUD_", env_file=".env", extra="ignore")

    api_key: str = ""
    api_keys: str = ""
    base_url: str = "https://ollama.com"
    model: str = ""
    timeout: int = 300
    max_retries: int = 3


class OllamaGatewaySettings(BaseSettings):
    """Oracle-hosted OpenAI-compatible Ollama gateway configuration."""

    model_config = SettingsConfigDict(env_prefix="OLLAMA_", env_file=".env", extra="ignore")

    base_url: str = ""
    model: str = ""
    api_key: str = ""
    timeout: int = 120
    max_retries: int = 2
    max_tokens: int = 1024
    max_context_tokens: int = 4096

    @property
    def clean_api_key(self) -> str:
        return self.api_key.strip().strip("\"'")

    @property
    def clean_model(self) -> str:
        return self.model.strip().strip("\"'")

    @property
    def normalized_base_url(self) -> str:
        raw = self.base_url.strip().strip("\"'").rstrip("/")
        if not raw:
            return ""
        if raw.endswith("/v1"):
            return raw
        return f"{raw}/v1"

    @property
    def is_configured(self) -> bool:
        return bool(self.normalized_base_url and self.clean_model and self.clean_api_key)

class LocalOllamaSettings(BaseSettings):
    """Self-hosted local Ollama server configuration."""

    model_config = SettingsConfigDict(env_prefix="OLLAMA_LOCAL_", env_file=".env", extra="ignore")

    base_url: str = "http://127.0.0.1:11434"
    model: str = ""
    embeddings_enabled: bool = True
    embedding_model: str = ""
    timeout: int = 120
    max_retries: int = 2
    enabled: bool = False


class OpenRouterSettings(BaseSettings):
    """OpenRouter OpenAI-compatible provider configuration."""

    model_config = SettingsConfigDict(env_prefix="OPENROUTER_", env_file=".env", extra="ignore")

    api_key: str = ""
    api_keys: str = ""
    base_url: str = "https://openrouter.ai/api/v1"
    model: str = ""
    timeout: int = 120
    max_retries: int = 3


class OpenAICompatibleSettings(BaseSettings):
    """Generic OpenAI-compatible endpoint configuration."""

    model_config = SettingsConfigDict(env_prefix="OPENAI_COMPAT_", env_file=".env", extra="ignore")

    api_key: str = ""
    api_keys: str = ""
    base_url: str = ""
    model: str = ""
    timeout: int = 120
    max_retries: int = 2


class NvidiaNimSettings(BaseSettings):
    """Nvidia NIM provider configuration (high-performance fallback)."""

    model_config = SettingsConfigDict(env_prefix="NVIDIA_", env_file=".env", extra="ignore")

    api_key: str = ""
    api_keys: str = ""
    base_url: str = "https://integrate.api.nvidia.com/v1"
    model: str = ""
    timeout: int = 120
    max_retries: int = 3


class GroqSettings(BaseSettings):
    """Groq provider configuration (cloud fallback)."""

    model_config = SettingsConfigDict(env_prefix="GROQ_", env_file=".env", extra="ignore")

    api_key: str = ""
    api_keys: str = ""
    base_url: str = "https://api.groq.com/openai/v1"
    model: str = ""
    timeout: int = 120
    max_retries: int = 3


class GeminiSettings(BaseSettings):
    """Google Gemini provider configuration (cloud fallback)."""

    model_config = SettingsConfigDict(env_prefix="GEMINI_", env_file=".env", extra="ignore")

    api_key: str = ""
    api_keys: str = ""
    base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    model: str = ""
    timeout: int = 120
    max_retries: int = 3



class ElevenLabsSettings(BaseSettings):
    """ElevenLabs configuration for TTS."""

    model_config = SettingsConfigDict(env_prefix="ELEVENLABS_", env_file=".env", extra="ignore")

    api_key: str = ""
    api_keys: str = ""
    api_key_1: str = ""
    api_key_2: str = ""
    api_key_3: str = ""
    api_key_4: str = ""
    base_url: str = "https://api.elevenlabs.io"
    voice_id: str = ""
    model: str = ""
    timeout: int = 120
    max_retries: int = 3


class AzureSpeechSettings(BaseSettings):
    """Azure Cognitive Services Speech configuration."""

    model_config = SettingsConfigDict(env_prefix="AZURE_SPEECH_", env_file=".env", extra="ignore")

    key: str = ""
    region: str = "centralindia"
    voice_name: str = "en-US-GuyNeural"

class ObsidianSettings(BaseSettings):
    """Obsidian vault configuration."""

    model_config = SettingsConfigDict(env_prefix="OBSIDIAN_", env_file=".env", extra="ignore")

    vault_path: str = str(PROJECT_ROOT / "data" / "obsidian_vault")
    enabled: bool = True


# ---------------------------------------------------------------------------
# Memory settings
# ---------------------------------------------------------------------------
class MemorySettings(BaseSettings):
    """Memory / vector-database configuration."""

    model_config = SettingsConfigDict(env_prefix="", env_file=".env", extra="ignore")

    chroma_persist_dir: str = str(PROJECT_ROOT / "data" / "chromadb")
    embeddings_enabled: bool = True
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    max_context_memories: int = 10
    max_context_tokens: int = 4000
    graphify_enabled: bool = True
    graphify_data_dir: str = str(PROJECT_ROOT / "data" / "graphify")
    graphify_auto_rebuild: bool = False
    graphify_max_context_entities: int = 5


# ---------------------------------------------------------------------------
# Server settings
# ---------------------------------------------------------------------------
class ServerSettings(BaseSettings):
    """FastAPI server configuration."""

    model_config = SettingsConfigDict(env_prefix="JARVIS_", env_file=".env", extra="ignore")

    # Keep a fresh installation private.  Set JARVIS_HOST explicitly when a
    # reverse proxy or another trusted network boundary is configured.
    host: str = "127.0.0.1"
    port: int = 8000
    debug: bool = True
    # Empty means no shared secret was configured. Authentication then fails
    # closed whenever it is required (for example, for a non-loopback host).
    secret_key: str = ""
    require_auth: bool = False
    approval_ttl_seconds: int = Field(default=900, ge=30, le=900)
    # Supabase / PostgreSQL database URL (required for production; no silent local SQLite fallback)
    database_url: str = ""
    deployment_profile: Literal[
        "local_dev", "personal_prod", "public_demo", "business"
    ] = "local_dev"
    jwt_secret: str = ""
    encryption_key: str = ""
    jwt_access_ttl_minutes: int = 60
    jwt_refresh_ttl_days: int = 7
    allow_self_registration: bool = False
    rate_limit_rpm: int = 40
    cost_ceiling_usd_daily: float = 0.0
    local_first_privacy: bool = False


# ---------------------------------------------------------------------------
# Master settings
# ---------------------------------------------------------------------------
class JarvisSettings(BaseSettings):
    """
    Root settings object that composes all sub-settings.

    Usage::

        from jarvis.config.settings import get_settings
        settings = get_settings()
        print(settings.ai_primary_provider)
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- AI routing ---------------------------------------------------------
    ai_primary_provider: str = "ollama_cloud"
    ai_fallback_providers: str = "opencode,nvidia,groq,gemini"
    ai_tool_selector_enabled: bool = False
    ai_tool_selector_provider: str = "groq"
    ai_tool_selector_model: str = ""
    ai_tool_selector_timeout: int = 10
    ai_tool_selector_max_tools: int = 20

    # --- Model gateway tuning ----------------------------------------------
    # Comma-separated provider=limit pairs, e.g. "groq=30,openrouter=40".
    provider_rpm_limits: str = ""
    # JSON per-1K-token prices, e.g. {"groq":{"prompt":0.0001,"completion":0.0002}}.
    # Empty means cost is reported as not configured rather than estimated.
    provider_prices: str = ""

    # --- Vision routing -----------------------------------------------------
    vision_provider: str = "ollama_cloud"
    vision_model: str = "gemma4:cloud"

    # --- Voice routing ------------------------------------------------------
    tts_provider: str = "azure"  # azure | edge_tts | elevenlabs
    stt_provider: str = "groq"  # groq | azure | elevenlabs

    # --- Platform: MCP, external connectors, coding-agent runner -----------
    # JSON array of MCP server configs: [{"server_id","name","endpoint_url",
    # "allowed_tools","risk_level","allow_private_network"}]. Credentials stay
    # in the environment; this file only lists non-secret connection details.
    mcp_servers: str = Field(default="", validation_alias="JARVIS_MCP_SERVERS")
    mcp_host_enabled: bool = Field(default=True, validation_alias="JARVIS_MCP_HOST_ENABLED")
    mcp_timeout_s: int = Field(default=20, validation_alias="JARVIS_MCP_TIMEOUT_S")
    # Outbound connector probes. Probes only run for configured connectors.
    connector_timeout_s: int = Field(default=10, validation_alias="JARVIS_CONNECTOR_TIMEOUT_S")
    # Coding-agent command template. Empty means "detect on PATH, never guess".
    coding_agent_command: str = Field(default="", validation_alias="JARVIS_CODING_AGENT_COMMAND")
    coding_agent_args: str = Field(default="run", validation_alias="JARVIS_CODING_AGENT_ARGS")
    coding_agent_timeout_s: int = Field(
        default=300, validation_alias="JARVIS_CODING_AGENT_TIMEOUT_S"
    )
    coding_agent_max_output_bytes: int = Field(
        default=200_000, validation_alias="JARVIS_CODING_AGENT_MAX_OUTPUT_BYTES"
    )

    # --- Logging ------------------------------------------------------------
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = Field(default="console")

    # --- Sub-settings (composed manually) -----------------------------------
    # Each sub-settings object reads its own ``*_`` prefixed environment
    # variables.  The ``validation_alias`` values stop the root settings from
    # interpreting unrelated ambient variables with these plain names (for
    # example ``OPENCODE=1`` or ``SERVER=...``) as nested model payloads.
    # Without the aliases, such a variable raises a ``ValidationError`` and
    # the whole application fails to start.
    opencode: OpenCodeSettings = Field(
        default_factory=OpenCodeSettings, validation_alias="JARVIS_OPENCODE"
    )
    ollama_cloud: OllamaCloudSettings = Field(
        default_factory=OllamaCloudSettings, validation_alias="JARVIS_OLLAMA_CLOUD"
    )
    ollama_gateway: OllamaGatewaySettings = Field(
        default_factory=OllamaGatewaySettings, validation_alias="JARVIS_OLLAMA_GATEWAY"
    )
    ollama_local: LocalOllamaSettings = Field(
        default_factory=LocalOllamaSettings, validation_alias="JARVIS_OLLAMA_LOCAL"
    )
    openrouter: OpenRouterSettings = Field(
        default_factory=OpenRouterSettings, validation_alias="JARVIS_OPENROUTER"
    )
    openai_compat: OpenAICompatibleSettings = Field(
        default_factory=OpenAICompatibleSettings, validation_alias="JARVIS_OPENAI_COMPAT"
    )
    nvidia: NvidiaNimSettings = Field(
        default_factory=NvidiaNimSettings, validation_alias="JARVIS_NVIDIA"
    )
    groq: GroqSettings = Field(default_factory=GroqSettings, validation_alias="JARVIS_GROQ")
    gemini: GeminiSettings = Field(
        default_factory=GeminiSettings, validation_alias="JARVIS_GEMINI"
    )
    elevenlabs: ElevenLabsSettings = Field(
        default_factory=ElevenLabsSettings, validation_alias="JARVIS_ELEVENLABS"
    )
    azure_speech: AzureSpeechSettings = Field(
        default_factory=AzureSpeechSettings, validation_alias="JARVIS_AZURE_SPEECH"
    )
    obsidian: ObsidianSettings = Field(
        default_factory=ObsidianSettings, validation_alias="JARVIS_OBSIDIAN"
    )
    memory: MemorySettings = Field(default_factory=MemorySettings, validation_alias="JARVIS_MEMORY")
    server: ServerSettings = Field(default_factory=ServerSettings, validation_alias="JARVIS_SERVER")

    @property
    def ai_primary_provider_explicit(self) -> bool:
        """Return True if AI_PRIMARY_PROVIDER was explicitly overridden."""
        value = self.ai_primary_provider.strip()
        return (
            "ai_primary_provider" in self.model_fields_set
            and bool(value)
            and value.lower() != "auto"
        )

    @property
    def effective_ai_primary_provider(self) -> str:
        """Resolve the active primary provider, preferring ollama_gateway when configured."""
        if self.ai_primary_provider_explicit:
            explicit = self.ai_primary_provider.strip()
            if explicit == "ollama_gateway" and not self.ollama_gateway.is_configured:
                return "ollama_cloud"
            return explicit
        if self.ollama_gateway.is_configured:
            return "ollama_gateway"
        raw = self.ai_primary_provider.strip()
        return "ollama_cloud" if not raw or raw.lower() == "auto" else raw

    @property
    def effective_ai_fallback_providers(self) -> list[str]:
        """Resolve fallback providers, keeping the existing default as first fallback."""
        configured_fallbacks = [
            n.strip() for n in self.ai_fallback_providers.split(",") if n.strip()
        ]
        primary = self.effective_ai_primary_provider
        fallbacks: list[str] = []
        if (
            not self.ai_primary_provider_explicit
            and primary == "ollama_gateway"
            and self.ai_primary_provider
            and self.ai_primary_provider.strip().lower() not in ("ollama_gateway", "auto")
        ):
            fallbacks.append(self.ai_primary_provider.strip())
        for name in configured_fallbacks:
            if name == primary or name in fallbacks:
                continue
            if name == "ollama_gateway" and not self.ollama_gateway.is_configured:
                continue
            fallbacks.append(name)
        return fallbacks

    @property
    def vision_provider_explicit(self) -> bool:
        """Return True if VISION_PROVIDER was explicitly overridden."""
        value = self.vision_provider.strip()
        return (
            "vision_provider" in self.model_fields_set
            and bool(value)
            and value.lower() != "auto"
        )

    @property
    def effective_vision_provider(self) -> str:
        """Resolve the active vision provider, preferring ollama_gateway when configured."""
        if self.vision_provider_explicit:
            explicit = self.vision_provider.strip()
            if explicit == "ollama_gateway" and not self.ollama_gateway.is_configured:
                return "ollama_cloud"
            return explicit
        if self.ollama_gateway.is_configured:
            return "ollama_gateway"
        raw = self.vision_provider.strip()
        return "ollama_cloud" if not raw or raw.lower() == "auto" else raw

    @property
    def effective_vision_model(self) -> str | None:
        """Resolve the active vision model."""
        if "vision_model" in self.model_fields_set and self.vision_model.strip():
            return self.vision_model.strip()
        if self.effective_vision_provider == "ollama_gateway":
            return self.ollama_gateway.clean_model or None
        return self.vision_model.strip() or None

    # --- Derived paths ------------------------------------------------------
    @property
    def data_dir(self) -> Path:
        """Root directory for all persistent data."""
        path = PROJECT_ROOT / "data"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def logs_dir(self) -> Path:
        """Directory for log files."""
        path = PROJECT_ROOT / "logs"
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache(maxsize=1)
def get_settings() -> JarvisSettings:
    """Return the singleton settings instance."""
    return JarvisSettings()
